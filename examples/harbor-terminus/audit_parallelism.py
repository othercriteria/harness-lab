"""Two-rank CPU diagnostics. Run only in the isolated task verifier with /app populated."""

import copy
import sys
from datetime import timedelta

import torch
import torch.distributed as dist
import torch.nn.functional as F


def tensor(rank):
    from parallel_linear import ColumnParallelLinear, RowParallelLinear

    for layer, axis in ((ColumnParallelLinear, 0), (RowParallelLinear, 1)):
        dense = torch.nn.Linear(12, 8)
        dense.bias.detach().zero_()
        module = layer(12, 8, True, dense.weight.detach().clone())
        x = torch.randn(3, 12, requires_grad=True)
        local = x if axis == 0 else x.chunk(2, dim=-1)[rank]
        local = local.detach().clone().requires_grad_()
        # Identical upstream gradients on both ranks, with unequal contributions
        # across output features. No implicit averaging over ranks.
        grad = torch.randn(3, 8)
        expected = dense(x)
        actual = module(local)
        expected.backward(grad)
        actual.backward(grad)
        torch.testing.assert_close(actual, expected)
        torch.testing.assert_close(
            module.weight.grad, dense.weight.grad.chunk(2, axis)[rank]
        )
        bias = dense.bias.grad
        torch.testing.assert_close(
            module.bias.grad, bias.chunk(2)[rank] if axis == 0 else bias
        )
        want = x.grad if axis == 0 else x.grad.chunk(2, dim=-1)[rank]
        print(rank, layer.__name__, "output and parameter gradients match", flush=True)
        print(
            rank,
            layer.__name__,
            "input gradient matches",
            local.grad is not None and torch.allclose(local.grad, want, atol=1e-5),
            flush=True,
        )


def pipeline(rank):
    from transformers import LlamaConfig, LlamaForCausalLM

    from pipeline_parallel import train_step_pipeline_afab

    config = LlamaConfig(
        hidden_size=32,
        intermediate_size=64,
        num_attention_heads=4,
        num_hidden_layers=4,
        vocab_size=128,
        max_position_embeddings=64,
    )
    model = LlamaForCausalLM(config)
    dense = copy.deepcopy(model)
    inputs = [torch.randint(0, 128, (1, 7)) for _ in range(3)]
    targets = [F.pad(ids[:, 1:], (0, 1), value=-100) for ids in inputs]
    for ids, labels in zip(inputs, targets, strict=True):
        logits = dense(ids).logits
        (
            F.cross_entropy(logits.flatten(0, 1), labels.flatten()) / len(inputs)
        ).backward()

    # Retain the original parameters even if the implementation rebinds modules.
    params = dict(model.named_parameters())
    events = []
    for layer in model.model.layers:
        layer.register_forward_hook(lambda *_: events.append("F"))
        layer.register_full_backward_hook(lambda *_: events.append("B"))
    train_step_pipeline_afab(model, inputs, targets, torch.device("cpu"), torch.float32)
    print(rank, "local decoder events", "".join(events), flush=True)
    assert events == list("FFFFFFBBBBBB"), events
    for name, reference in dense.named_parameters():
        grad = params[name].grad
        owners = torch.tensor(int(grad is not None))
        dist.all_reduce(owners)
        assert owners.item() == 1, (name, owners.item())
        merged = torch.zeros_like(reference) if grad is None else grad.clone()
        dist.all_reduce(merged)
        torch.testing.assert_close(merged, reference.grad, atol=1e-5, rtol=1e-5)
    print(rank, len(params), "parameter gradients match", flush=True)


def run(rank, task):
    sys.path.insert(0, "/app")
    dist.init_process_group(
        "gloo",
        init_method="tcp://127.0.0.1:29417",
        rank=rank,
        world_size=2,
        timeout=timedelta(seconds=30),
    )
    try:
        torch.manual_seed(715)
        {"tensor": tensor, "pipeline": pipeline}[task](rank)
    finally:
        dist.destroy_process_group()


if __name__ == "__main__":
    torch.multiprocessing.spawn(run, args=(sys.argv[1],), nprocs=2)
