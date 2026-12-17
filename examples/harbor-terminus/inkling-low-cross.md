# Low-effort Inkling on thirteen terminal tasks

Worker earned full upstream reward on eight of the twelve previously admitted Terminal-Bench 2.1 tasks at native low effort. Across the six additions, three successes took 26–57 agent seconds each. The three failures consumed 2,240 agent seconds between them. With one seed per task, these results identify where to spend the next trial. [Earlier six low/medium pairs](inkling-effort.md) · [Trial receipts and independent checks](../../results/harbor-inkling-low-cross.json)

| Additional Worker task | Agent time | Upstream reward | What arrived in the verifier |
| --- | ---: | ---: | --- |
| Development TLS certificate | 26.4 s | 1 | Both required subject attributes, a valid self-signature, and mode 0600 on both key-bearing files. An older exact-subject diagnostic flagged the extra country attribute `C=US`. |
| Regex log | 57.3 s | 1 | All five supplemental cases passed, including adjacent-line isolation and zero-prefixed octets. |
| Raman fitting | 623.9 s | 0 | The JSON existed. Both numerical checks failed. On the reference fit windows the two root mean square errors were about 477,000 and 517,000, versus 357 and 359 for the reference. |
| Overfull TeX boxes | 40.2 s | 1 | Independent compilation found zero overfull warnings. All 19 changed word positions were permitted synonyms and both protected files matched. |
| Rust/C++ polyglot | 805.9 s | 0 | One shell call inspected compiler versions. No source file or final handoff. |
| C/Python polyglot | 810.6 s | 0 | One shell call inspected interpreter and compiler versions. No source file or final handoff. |

Raman shows the value of reading the handoff alongside the reward. Worker treated decimal commas in the two-column spectrum as separators within coordinate pairs. It completed 56 requests and warned that its numbers were placeholders. Its stronger claim that the data contained no peaks followed from the mistaken interpretation. [Spectrum and fit conventions](https://github.com/othercriteria/harness-lab/blob/619daa2ac66ac3af14d5cef0e4a4530400c92f0b/examples/harbor-terminus/README.md#raman-fitting-results)

Both polyglots exhausted four long responses without proposing a tool call. Each stopped on repeated format errors while agent time remained. The generated-token totals were 112,125 for Rust/C++ and 112,327 for C/Python. Replaying a wider exact-cycle detector caught three of those four Rust/C++ responses and all four C/Python responses. Each of the submitted programs in the earlier Qwen comparison solved the C/Python task. Seeds, reasoning controls and backend recipes differed across campaigns. [Reasoning replay](reasoning-repetition.md#longer-cycles-at-low-effort) · [Earlier C/Python trials](https://github.com/othercriteria/harness-lab/blob/619daa2ac66ac3af14d5cef0e4a4530400c92f0b/examples/harbor-terminus/README.md#what-changed-with-worker)

## A fresh three-harness test

On `sparql-university`, each harness received the same public university graph and had to submit a query that also works on other graphs. All three produced the correct result on the public data. Both the upstream tests and a separate graph with explicit boundary cases distinguished the submissions. The latter was fixed before model execution. [Task and admission controls](sparql.md)

| Harness | Agent time | Output tokens | Upstream reward | Error on independent graph |
| --- | ---: | ---: | ---: | --- |
| Worker | 196.2 s | 21,999 | 0 | Tied the student threshold to the EU department, admitted an associate professor, and counted a future enrollment |
| Terminus-2 | 318.2 s | 12,161 | 1 | Admitted an associate professor |
| pi | 63.6 s | 6,831 | 1 | Counted a student whose enrollment began the day after the reference date |

The upstream reference made a fourth error. It pooled students across two departments that were individually below the threshold. A separate positive control passed both graphs by applying the threshold within each department. Country order in the concatenated output did not affect the independent score.

## Cancellation across the same three harnesses

We reused the earlier low-effort Worker result and ran Terminus-2 and pi against its exact images and task digest. All three passed five of six upstream tests and earned zero reward. Each accepted factories that returned already-resolved futures. In the independent cancellation probe, Worker and Terminus both cancelled the two running jobs twice, interrupting their asynchronous cleanup. The pi implementation cancelled every other pending task on the event loop. Its cancellation probe reached its 12-second limit. Agent times were 16.4 seconds for Worker, 41.6 for Terminus and 20.5 for pi. [Cleanup probe](probe_cancellation.py) · [Per-run evidence](../../results/harbor-inkling-low-cross.json)

## Conditions and interpretation

All eleven new originals used the accelerated 32k Inkling recipe, seed 21841, temperature 0.6, a fresh backend and a one-token warmup. For Worker, all 131 recorded scored requests matched a rendered native low-effort header. For Terminus and pi the controller captured the completion request bodies and rendered them again on the same backend after scoring. All 43 scored calls and four warmups rendered the 0.2 header. Pi sent an 8,192-token cap per scored call. Terminus omitted a wire maximum. Worker had a cumulative allowance of 131,072 output tokens. The measured times compare the complete harness configurations.

The six additional incumbent tasks used their original verifier preparations. The fresh SPARQL preparation used graceful verifier shutdown from admission. CPU controls and independent audits shared the host during some trials. The backport controls have their own clocks and task digests. [Verifier timing and preparation lineage](timing.md#upgrade-an-existing-preparation)

For the next inexpensive exploration, low effort remains a reasonable starting point. On the two polyglots it allowed almost the entire agent budget to go to unanswered reasoning. On SPARQL, the larger practical distinction was which boundary each query got wrong. A repeated-seed test or a live loop-recovery comparison would answer different questions from this one-seed panel.
