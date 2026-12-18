# What costs 19 seconds on a short job?

For the [three maintenance jobs](../../results/worker-package-smoke-374.json) behind [#376](https://github.com/othercriteria/harness-lab/issues/376), **about 16 seconds went to starting a new inference server and reaching readiness**. Each job released that server. Running several jobs in the same GPU session kept background services gated, but each still loaded its own weights.

The [local Maintainer pilot](maintainer-decisions.md) used the same Swift recipe. Its median gap rose to 24.72 seconds. All nine jobs displaced a resident Ollama model. Restoring it alone accounted for about 4.21 seconds per job. In the earlier three jobs there was nothing to displace.

## Reconcile the clocks

Use [the timing command](../delegation-artifacts.md#account-for-dispatch-time) on the original operator store. All entries below are seconds. The five columns after the gap, plus weight verification below 0.003 seconds, partition the gap before rounding.

| Assignment | Dispatch | Task | Gap | Before server owner | Load to ready | Client extra | Owner remainder | After owner sample |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Verifier plan tests | 36.79 | 17.88 | 18.91 | 1.23 | 15.97 | 0.05 | 0.73 | 0.93 |
| Dedicated host tests | 36.93 | 17.33 | 19.60 | 1.24 | 15.93 | 0.09 | 0.77 | 1.58 |
| Private checker docs | 58.90 | 39.43 | 19.47 | 1.23 | 16.00 | 0.07 | 1.03 | 1.14 |

The dispatcher starts at submission and finishes after cleanup and result collection. Caller polling can delay seeing that result. It cannot extend the recorded dispatch. The task clock includes isolated verification, which took 0.19–0.26 seconds here. The client process runs slightly longer than that task clock.

The server owner's resource samples bound its interval. The first follows outer admission and wrapper startup. The last follows server shutdown. Readiness includes polling and the owned-listener checks. The owner remainder includes setup, guards and shutdown that lack separate timers. Before and after the samples, the wrappers, resource checks, service operations and collection also lack complete individual clocks. For the nine pilot jobs, we estimated one part of the tail using wall timestamps from the first pre-restore connection inspection to the last Ollama restore response. That interval includes the idle check and excludes subsequent confirmation. It is a subset of the tail.

## Does it recur?

The 100 most recent submissions on this host before the probe included 98 completed jobs and two Tinfield starts stopped by the swap guard. The latter consumed 110.47 and 92.61 seconds without reaching a task clock. Among completed jobs the median gap was 24.47 seconds. Here are the larger groups, with separate medians for jobs that displaced an Ollama model. These are observational comparisons across dates and assignments.

| Profile | No displacement, count | Median gap | Displacement, count | Median gap |
| --- | ---: | ---: | ---: | ---: |
| Swift-Inkling 32K DSpark 7 | 4 | 19.20 s | 23 | 24.89 s |
| Inkling 32K DSpark 2 | 5 | 21.42 s | 16 | 25.31 s |
| Inkling 32K | 12 | 19.68 s | 10 | 24.42 s |
| Qwen3.8 27B RANA layout 32K | 3 | 21.17 s | 8 | 25.75 s |

## Can fresh servers load faster?

We replayed two short assignments in opposite loading orders. Within a pair we pinned the submitted bytes, brief, checker, seed, protocol, backend, target and draft weights. Only the server configuration file differed in the frozen runtime, with a distinct profile name and `--load-mode`. All four jobs held the exclusive GPU lease during execution, used separate workspaces and evaluators, reached 49 of 49 target layers and 4 of 4 draft layers on GPU, and verified cleanup. Each restored the displaced model. The session restored the managed services. All four produced valid advice records. Case 05 still missed the import leak, and both case 06 responses still needed independent Node verification.

| Order | Case | Mode | Load to ready | Task | Dispatch |
| ---: | --- | --- | ---: | ---: | ---: |
| 1 | 05 | Memory mapped | 42.47 s | 17.46 s | 68.41 s |
| 2 | 05 | Direct I/O | 6.37 s | 24.70 s | 40.20 s |
| 3 | 06 | Direct I/O | 6.37 s | 14.20 s | 29.13 s |
| 4 | 06 | Memory mapped | 5.50 s | 14.98 s | 29.34 s |

We did not flush the host caches. After the first mapped load, `fincore` reported the full 15 GiB target resident. Both direct loads then ran much faster than the preceding nine direct loads. The server logs confirm direct I/O was selected. This sequence cannot separate filesystem caching from the mode's direct effect. The last two jobs returned byte-identical decisions, with nearly equal dispatch time despite different load times.

Keep `apprentice-swift-32k-dspark7-v2` for ordinary jobs. For a predeclared batch on this host, `apprentice-swift-32k-dspark7-mmap-v1` is an experimental alternative. At 16 seconds per ordinary launch, a 42.5 second first launch would need three subsequent launches saving roughly 10 seconds each to pay back. A nine-job batch might save about 50 seconds if that pattern persists. This projection excludes changes in task time. An already warm cache, eviction or a different filesystem changes the calculation.

The next test should compare **whole batches** starting from recorded file residency, charging any preparation. Keep the first launch in each total. Compare a direct-only sequence with mapped loading and with a mapped first job followed by direct loads. Keep the per-job process boundary, service restoration, memory guard and artifact checks. There is no need to share a live model or a prompt cache to try this.

[Phase medians, original jobs and paired receipts](../../results/dispatch-timing-376.json) · [Earlier model residency analysis](https://github.com/othercriteria/harness-lab/issues/19)
