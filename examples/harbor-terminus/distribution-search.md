# Five ways to hit two KL targets

In [Terminal-Bench 2.1’s distribution search](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/distribution-search), Worker must write a Python script that produces 150,000 probabilities. For uniform distribution U and submitted distribution P, both KL(P∥U) and KL(U∥P) must be within 0.001 of 10. The brief leaves the logarithm base implicit. The blind reviewer and upstream tests both used natural logs.

**All five Workers passed all four upstream checks.** Harbor transfers only `/app/dist.npy`. To check the script requirement separately, we recovered each final Python script from a recorded file write or literal Bash heredoc. All five regenerated the submitted file byte for byte in fresh offline agent containers with one numerical thread. That setting mattered on this machine.

## Same score, different distributions

| Worker | Agent | Verifier | Requests | Resets | Generated tokens | Entries above uniform | Largest probability |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stock Inkling 32K | 86.5 s | 6.5 s | 13 | 0 | 9,982 | 104 | 0.2302 |
| Swift Inkling 64K | 110.8 s | 6.2 s | 16 | 0 | 14,162 | 8 | 0.1599 |
| Varloop 32K | 206.7 s | 6.4 s | 45 | 1 | 16,706 | 1 | 0.8638 |
| Swift Inkling 32K | 239.2 s | 6.2 s | 30 | 2 | 30,906 | 7 | 0.1555 |
| DaisyRose 32K | 272.1 s | 8.2 s | 10 | 1 | 23,041 | 7 | 0.1555 |

One warm attempt per recipe at seed 24023. Times exclude model loading and prefix warmup. This brings coverage from [22 tasks](scheme.md) to 23 of 89 in the pinned release. No reply hit its length limit, no reasoning loop was interrupted and no run reached the three resets needed to fire the [survey detector](worker-recovery.md). The 64K Swift attempt avoided two resets but also took a different numerical approach. This is a useful fresh smoke test, with too few trials to rank the recipes or estimate the effect of context size.

The forward target fixes the entropy of P at log(150,000) − 10, about 1.918 nats. A uniform distribution with that entropy would need about 6.8 outcomes. Rounding to seven equally likely outcomes misses the tolerance, and assigning zero probability anywhere makes the reverse divergence infinite. One way through is to give six entries equal high probabilities, a seventh a smaller probability, and the rest a tiny positive value. Adjusting the split changes entropy. The numerous tiny entries dominate the average log probability that sets the reverse divergence.

The **blind solution** used nested bisection on that construction. Swift 32K used least squares on log probabilities, and DaisyRose used a root finder. Swift 64K used two intermediate entries. Stock used four large and 100 intermediate entries. **Varloop** put 86% of the total mass on a single entry. Even the upstream reference looks different, with 6,327 entries above uniform. Two equal divergence scores leave considerable freedom in what the distribution looks like.

## What the traces add

* **An optimizer’s success flag can mislead.** Varloop first saved an array with divergences of 10.31 and 9.01. It kept working and replaced the file after checking the full vector. Its final values were accurate. Its caveat that it had explored only the chosen three-level family overlooks an earlier two-level probe.
* **An exact-looking sum depends on the reduction.** Stock reported a sum of exactly 1.0, as printed by NumPy. Independent summation with `math.fsum` gave 1.0000000000000004. That difference has no bearing on acceptance. We independently checked positivity, mass and both divergences after normalization. The largest absolute divergence error across the five files was below 0.0000000001.
* **The environment consumed real turns.** All five Workers encountered an OpenBLAS thread creation failure, six failed calls in total. They worked around it. In a separate CPU control the one-CPU container could see 48 CPUs through affinity. Importing NumPy and SciPy left 48 threads. Importing the optimizer then failed while starting another pool. Setting only `OPENBLAS_NUM_THREADS=1` made both imports succeed with one thread. [Reproduction and scope of the proposed fix](https://github.com/othercriteria/harness-lab/issues/315#issuecomment-7786378555)

## Reproduction

From a Lab dev shell, use a fresh bulk directory and follow the [offline setup and warm attempt instructions](README.md#set-up-a-task-by-name).

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" distribution-search
```

Append `distribution-search worker --profile PROFILE --seed 24023` to the restoring `pair.py` launch, using the exact profile IDs in the [panel receipt](../../results/harbor-distribution.json). The declared agent and verifier limits are 3,600 seconds **each**. Allow additional time for loading, setup and cleanup in the outer lease. The reference, empty and scripted transfer controls earned 1, 0 and 0 respectively. A fresh reviewer saw only the public brief and sealed a first solution before feedback. It passed all four checks in isolation.

The agent image retains upstream NumPy 2.1.2 and SciPy 1.15.3. A separate verifier installs the requested NumPy 2.3.0 and pytest dependencies from hash-locked wheels. The scored environments had no added thread override. Only the post-run script replays used a common `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1` environment. The receipt distinguishes script replay, numerical audit, handoff review and upstream reward.
