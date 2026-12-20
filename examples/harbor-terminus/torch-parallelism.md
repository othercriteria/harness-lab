# Can Worker check distributed code on one workstation?

One GPU serves Muse Glimmer 1.5. The generated code runs on CPU ranks in a networkless container. Gloo uses the container's own loopback interface. Two tasks from the [pinned Terminal-Bench 2.1 release](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks) exercise different kinds of coordination.

- `torch-tensor-parallelism` splits a linear layer across processes. The output, weights, bias and parameter gradients should agree with an ordinary layer. PyTorch stores the output dimension first, so a logical column split slices physical rows.
- `torch-pipeline-parallelism` distributes a Llama model's layers and runs all microbatches forward before starting backpropagation. Labels are already aligned, and token IDs stay integral. The upstream verifier compares backward activations in input order. A reverse-order backward schedule could respect the phase boundary yet fail this comparison.

| Task | Seed | Worker | Verifier | Resets | Handoff | Reward |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Tensor | 51701 | 176.7 s | 35.4 s | 0 | Submitted | 1 |
| Pipeline | 51702 | 249.6 s | 22.4 s | 1 | Submitted | 0 |

The [development inventory](../../results/harbor-parallelism-inventory.json) went from 42 to **44 of 89 tasks attempted**, with 45 untouched. Across models, harnesses and revisions, 31 tasks have at least one valid reward of 1, up from 30. Counting only the earliest retained graded result per task gives 26, up from 25. We exclude scripted controls. Task selection, repeat counts and preparation vary, so these totals describe coverage and cannot rank agents against a leaderboard.

## Reproduce the offline setup

From the [Harbor dev shell](README.md#set-up-a-task-by-name), choose a fresh experiment directory. The task names below work with the usual [warm Worker command](README.md#run-one-warm-attempt-per-task).

```sh
export HARBOR_SMOKE_ROOT="$LOCAL_HARNESS_ROOT/research/my-parallelism"
poe harbor-setup "$HARBOR_SMOKE_ROOT" torch-tensor-parallelism torch-pipeline-parallelism
```

Both upstream images start with an empty Ubuntu workspace. The [preparation](prepare.py) installs the same Python 3.13 and [CPU PyTorch 2.7.0](torch-parallel-linux-amd64.txt) environment on both sides. The pipeline task also gets [Transformers 4.55.0](transformers-parallel-linux-amd64.txt). We moved online installation to image build time. We kept the briefs, pytest checks, reward logic and 900 s agent clocks. Only the requested Python module transfers to a fresh verifier. The solver gets one CPU and 8 GiB, the verifier two CPUs and 4 GiB. Each numeric thread pool defaults to one thread.

The upstream reference scored 1 on each task. The unchanged workspace and the scripted edit control scored 0 on both. Independent readers saw only the respective public brief and runtime versions. Their sealed first attempts passed 13 tensor tests and four pipeline tests. These controls do not count as local model attempts.

## Independent checks

[The extra probe](audit_parallelism.py) runs in a fresh isolated verifier with just the submitted module and probe in `/app`. Inside that container, run `python3.13 -IB audit_parallelism.py tensor` or `python3.13 -IB audit_parallelism.py pipeline`. Keep the network and resource limits in place. Do not import submissions on the host.

The tensor probe replaces the upstream sum loss with a nonuniform gradient. It compares input gradients separately because the brief asks about weight and bias gradients. The pipeline probe uses three microbatches and a smaller model. On each rank it records the order of local decoder events and checks that every parameter has exactly one gradient owner across both ranks. It compares all 39 parameter gradients with a dense run. The upstream references and independent submissions passed both probes.

## What the traces show

We ran one warm Worker attempt per task with text-only Muse Glimmer 1.5 INT4, DFlash 7, high effort and a 32K context. Each attempt had its own backend. These are development observations with possible training exposure. [Recipe, image identities, controls and diagnostic results](../../results/harbor-torch-parallelism.json)

### Tensor parallelism

The submission passed all 13 upstream tests. Both ranks also matched the dense outputs and parameter gradients in the extra probe. **An earlier layer would get the wrong gradient** if it expected a complete gradient on each copy of the column layer's input. Each rank computed only its own contribution. The row layer's input slices matched. The public brief specifically names the weight and bias gradients.

Worker cited 126 lines marked OK in a successful check across one, two and four ranks. Seven came from an unconditional placeholder, one per rank. The script exercised gradients with bias enabled. With bias disabled it checked for absent biases and compared row outputs. The handoff overstated that coverage. The upstream tests independently checked weight gradients with bias disabled. The placeholder first appeared when Worker regenerated a rejected scratch file through Bash. [Draft recovery follow-up](https://github.com/othercriteria/harness-lab/issues/518)

### Pipeline parallelism

After a checkpoint, Worker found that it was sending gradients into the first stage's input, bypassing that stage's layers. It saved each stage's output and started backpropagation there. Its final check reported matching loss and gradients on one and two ranks. The handoff explicitly left hook comparisons open.

Both upstream numerical tests failed on the first backward observation at the output head. Worker traversed microbatches in reverse. The brief orders the two phases but leaves the order within the backward phase unspecified. In the independent two-rank probe, both ranks ran all six local forwards before any backward, and all 39 parameter gradients matched the dense baseline with exactly one owner each.

To isolate the discrepancy, we copied the submission and replaced only `reversed(range(num_microbatches))` with `range(num_microbatches)` in the backward loop. The same verifier image then passed all four tests. This diagnostic used verifier feedback. **The original reward stays 0.**

### Two clocks and three exit signals

Worker initially gave Python 60 seconds inside a 10-second tool call. The supervisor stopped the call. On retry Worker allowed 100 seconds for the whole command and 90 seconds for Python, leaving time to report the status and tail the log. That took 12.8 seconds in total.

On the pipeline task, a Python exception in tool 008 produced both a printed exit status of zero and a successful shell receipt. The last process in the pipeline was `tail`. Worker spotted the traceback and repaired the communication calls. A later script printed a failed numerical comparison and exited normally. A supervisor stop, a shell exit and a test outcome answer different questions. [Timeout follow-up](https://github.com/othercriteria/harness-lab/issues/517)
