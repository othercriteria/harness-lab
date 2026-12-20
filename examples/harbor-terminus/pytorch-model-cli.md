# Does the MNIST command actually use its weights?

[Terminal-Bench 2.1](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/pytorch-model-cli) gives the agent a PyTorch checkpoint, model definition, sample PNG and source for two small libraries. It asks for a binary, the JSON weights it reads and a text file with the sample prediction. The upstream checks compare output on the sample and the first 50 MNIST test images. Those examples alone cannot tell whether a program reads the supplied weights or embeds them at build time.

## Independent check

In another disposable verifier, [the probe](audit_mnist.py) computes predictions directly from the checkpoint for test indices 50 through 81. It removes the checkpoint before launching the submitted program. It checks the process exit and output format, compares the digits, then changes one output bias in a separate JSON file. The same image should now produce a different digit. The probe looks up the bias by value and reports when it cannot identify it. The public task leaves JSON layout open.

This is a diagnostic. Changing one bias tests one dependency on the input file. It cannot establish that every weight is used. The upstream reward stays separate.

## Rehearsal and preparation

Run `poe harbor-setup "$HARBOR_SMOKE_ROOT" pytorch-model-cli` with a new root as in the [Harbor guide](README.md). Preparation installs the compiler and CPU PyTorch 2.7.0 from the upstream solution before disabling the network. The [verifier stage](mnist-verifier.Dockerfile) uses CPU PyTorch 2.7.1 and torchvision 0.22.1, checks the four MNIST archive hashes and rehearses dataset loading offline. Only `cli_tool`, `weights.json` and `prediction.txt` transfer to a clean verifier. Run the supplemental probe there in a **separate disposable copy**, never on the host or in the scoring container.

The upstream reference earned 1. The empty and scripted edit controls earned 0. A blind reviewer saw only the public prompt and starter files. It inferred grayscale intensities divided by 255 and preserved the checkpoint's key names. The sealed first solution passed all six tests without feedback. Both it and the reference matched all 32 additional predictions and changed the last prediction to 7 with the modified weights.

## What Glimmer delivered

**Worker earned 1, but I would request a change before accepting the CLI.** Muse Glimmer 1.5 INT4 used high effort, DFlash 7, a 32K context and seed 52201. It submitted after 13 model requests and 14 tool calls without a context reset. The agent took 73.3 s of its 900 s allowance and the separate verifier took 10.5 s. [Trial, controls and diagnostics](../../results/harbor-pytorch-model-cli.json)

Glimmer compared raw pixels, inverted pixels and pixels divided by 255. Both raw and scaled pixels gave 2 on the sample, so that example could not settle the choice. It chose division by 255, fixed two incorrect library function names after a compile failure, and compared six synthetic grayscale cases with PyTorch. The RGB check was weaker. It printed the right digit for the same circle rendered as RGB, but its assertion would accept any successful exit. The submitted executable passed all six upstream tests, matched the 32 additional predictions and respected the changed bias.

### What the score missed

Worker intentionally refreshed `prediction.txt` in both the caller's directory and the executable's directory. Its own observation `o0011` showed both files. The handoff omitted this behavior.

In a follow-up after seeing the code, we started each of three clean verifier copies with the submitted files. We saved MNIST test image 2 (zero-based) as `/app/third.png`, put a sentinel in `/tmp/prediction.txt`, changed directory to `/tmp` and invoked `/app/cli_tool /app/weights.json /app/third.png`. All three programs printed 1.

| Submission | Caller’s existing file | Sample in `/app` |
| --- | --- | --- |
| Reference | Preserved | Still 2 |
| Blind solution | Preserved | Still 2 |
| Glimmer Worker | Overwritten with 1 | Replaced with 1 |

The brief leaves open whether to update the sample on every invocation. There is no reason to overwrite an unrelated file in the caller’s directory. [Follow-up on receiving review](https://github.com/othercriteria/harness-lab/issues/522)

This brings the [previous inventory](../../results/harbor-parallelism-inventory.json) to **45 of 89** distinct tasks attempted, 32 with a reward of 1 somewhere and 27 with a 1 on the earliest retained graded attempt. These are development runs across different agents and settings. Assume training exposure.
