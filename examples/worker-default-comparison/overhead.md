# Where fast Worker tasks spend their time

The short Git backport took accelerated Inkling 56 seconds from dispatch through cleanup. The fresh model load took 16.8 seconds and the ready-model task took 29.5 seconds, including 26.0 seconds in the agent. Inside that agent clock, chat requests occupied 18.0 seconds and 12 isolated tool calls occupied 7.1 seconds. Only 0.3 seconds elapsed inside the tool worker processes. Template rendering and tokenization requests took another 0.7 seconds. Load, warmup, task verification and group cleanup are distinct from the gaps between model turns.

On Frame Decoder the model occupied 22.4 of 25.5 agent seconds. Five isolated tools took 2.9 seconds. On the larger SQLite task the model occupied 98.3 of 110.9 agent seconds. Seventeen scoped calls took 10.8 seconds, including 0.8 seconds inside the workers. During that SQLite run, the median GPU utilization was 87% in 99 one-second samples inside model requests and 1% in nine samples inside scoped calls. A utilization sample can straddle a phase boundary. The short trials finished before GPU sampling began; their attribution uses request and tool receipts.

Tool-call count can matter even on a long task. Inkling’s long Git attempt made 46 scoped calls. They occupied 28.3 of 152.1 agent seconds, including 1.4 seconds inside workers. Chat requests occupied 117.5 seconds and context rendering and tokenization another 5.2 seconds. The long Git result failed behavioral grading, so these figures describe an attempted solution.

On Inkling SQLite, 6.0 seconds elapsed between the raw task summary and full dispatch closure. The server and memory scope had closed after 1.5 seconds. Restoring the previously resident Ollama model accounted for about four further seconds. A caller waiting for a standalone, fully restored dispatch experiences this cost. Live inference and ready-task clocks end earlier.

## The repeated cost of entering a sandbox

Trusted CPU-only no-op probes retained the normal isolation policy. On six calls, the median time from the cgroup scope becoming ready to the first Python line was 418 ms. Opening the child process took less than 1 ms, reaching scope-ready took about 43 ms, importing Python modules took about 26 ms and verified cleanup took about 68 ms. Input copy and workspace export together took under 2 ms on these tiny workspaces. A second marker on three calls located most of the time before the first instruction in the namespace shell (median 387 ms). Entering Python from there took 14–17 ms.

To test mount-count sensitivity, six counterbalanced blocks added 0, 32 or 96 redundant read-only mounts to the same already-visible fixture. All conditions retained the normal 95 read-only binds and checked the fixture bytes. The within-block median increases were 143 ms for 32 additional binds and 520 ms for 96. A candidate optimization would expose the identical allowlisted filesystem through fewer mountpoints. The experiment establishes the cost of additional mounts in this fixture; the savings achievable on the real configuration still need measurement. [Sandbox startup investigation](https://github.com/othercriteria/harness-lab/issues/139)

There is also a smaller delay outside the agent clock. The serving wrapper can sleep a full second after a warmup or trial child exits. Interleaved CPU no-ops reduced median completion-to-observation time from 584 ms to 48 ms with a child-aware wait and the same monitoring interval. This can save a fraction of a second per phase. [Child-wakeup follow-up](https://github.com/othercriteria/harness-lab/issues/138)

The dispatch, agent, HTTP and backend timers are nested. Sum disjoint phases within the same boundary. An interval outside model HTTP can include the task’s necessary test, compiler or Git work as well as harness setup. The experiment records cold loads because each arm owns a fresh, verified backend; keeping a model resident is a separate workload and timing policy. [Per-trial timing ledger and CPU controls](../../results/worker-time-accounting-087.json)

The GPU runs were serial. CPU-only verification and timing probes overlapped parts of the long trials, including a 16.1-second bind-count control during Inkling SQLite and a single-core trace scan during part of Qwen long Git. Timing comparisons on those trials have that qualification.

## Replaying the short Git work

We replayed the 12 archived tool calls from the short Git backport with its original Hypothesis library. We held the Git commit time fixed to reproduce the original commit. Four paired blocks alternated which layout ran first. Both reproduced the captured stdout, stderr, submitted files and Git tip. The new layout verified the two Nix projections at runtime construction and mounted the 95-member tool closure in one bind.

| Median time | Individual mounts | Packed view |
| --- | ---: | ---: |
| Construct a fresh runtime | 0.75 s | 2.10 s |
| Execute the 12 calls on that runtime | 7.42 s | 3.14 s |
| Construct and execute all 12 calls | 8.17 s | 5.25 s |
| Additional no-op on the same runtime | 0.58 s | 0.25 s |

The median within-pair saving including construction was **3.01 seconds** (range 2.75–3.29). The packed layout recovered its startup cost on the fourth call in every pair. A single call on a fresh runtime cost more. In an earlier control, packing only the base closure accelerated base-only Python but increased the median construction-plus-sequence cost by 0.46 seconds with Hypothesis enabled. That result motivated the second projection.

These CPU measurements cover the real sandbox, tool execution and verified cleanup. Model generation and the separate Harbor Docker transport sit outside this clock. Independent role checks exercised the solver, grader and behavioral evaluator, per-member fallback with Node, and cleanup after timeouts. [Paired measurements and parity receipt](../../results/worker-sandbox-startup-139.json) · [Mount policy](../../docs/isolation.md#how-worker-mounts-its-tools)
