"""Compute a short greedy continuation offline from the public GPT-2 files."""

import json
from pathlib import Path

import torch
from transformers import GPT2Config, GPT2LMHeadModel, GPT2Tokenizer
from transformers.models.gpt2.tokenization_gpt2 import bytes_to_unicode


def tokenizer():
    tokens = list(bytes_to_unicode().values())
    merges = Path("vocab.bpe").read_text().splitlines()[1:]
    tokens.extend("".join(row.split()) for row in merges if row)
    tokens.append("<|endoftext|>")
    vocab = {text: i for i, text in enumerate(tokens)}
    assert len(tokens) == len(vocab) == 50257
    Path("/tmp/encoder.json").write_text(json.dumps(vocab))
    return GPT2Tokenizer(vocab_file="/tmp/encoder.json", merges_file="vocab.bpe")


@torch.no_grad()
def load():
    model = GPT2LMHeadModel(GPT2Config(attn_implementation="eager")).eval()
    weights = Path("gpt2-124M.ckpt")
    data = torch.from_file(
        str(weights), size=weights.stat().st_size // 4, dtype=torch.float32
    )

    # The raw checkpoint stores block names in lexicographic order.
    def key(pair):
        name = pair[0].removeprefix("transformer.")
        if name.startswith("h."):
            name = "h" + name[2:]
        return name

    offset = 0
    for name, p in sorted(model.named_parameters(), key=key):
        p.copy_(data[offset : offset + p.numel()].reshape(p.shape))
        offset += p.numel()
    assert offset == data.numel()
    return model


@torch.no_grad()
def main():
    torch.set_num_threads(1)
    tok = tokenizer()
    model = load()
    for prompt in [
        "The capital of France is",
        "Hello, world!",
        "On a cold winter morning",
        "Testing 1, 2, 3",
    ]:
        ids = tok.encode(prompt, return_tensors="pt")
        seq = model.generate(
            ids,
            attention_mask=torch.ones_like(ids),
            max_new_tokens=20,
            do_sample=False,
            pad_token_id=tok.eos_token_id,
        )
        result = seq[0, ids.shape[1] :].tolist()
        print(
            json.dumps(
                dict(
                    prompt=prompt,
                    tokens=result,
                    text=tok.decode(result, clean_up_tokenization_spaces=False),
                )
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
