# Which Inkling recipe can carry the five-task Worker queue?

> Study record. Decisions and commands below describe this experiment. See the [working ladder](../ladder.md) for current selections.

**Swift-Inkling is the working choice for Release, Frame and Event.** It delivered 21 reviewed successes in 52.2 minutes across the five-task panel. Stock delivered 19 in 76.1 minutes, variable-loop 18 in 72.0. Every arm completed all 40 attempts. The predeclared goal of four successes on each task remained out of reach for all three. Stock came closest because it earned one SQLite success. [Scored workload, per-trial clocks and reviews](../../results/inkling-overnight-workload.json)

| Eight attempts per cell | Stock | Swift | Variable-loop |
| --- | ---: | ---: | ---: |
| Release | 7 | 8 | 8 |
| Frame | 7 | 8 | 8 |
| Event v12 | 4 | 5 | 2 |
| SQLite v8 | 1 | 0 | 0 |
| Two-branch Git | 0 | 0 | 0 |
| Reviewed successes / 40 | 19 | **21** | 18 |
| Successes credited toward quotas / 20 | **13** | 12 | 10 |
| Ready-model minutes summed over all attempts | 55.9 | **34.4** | 53.6 |
| Elapsed minutes through last verdict | 76.1 | **52.2** | 72.0 |

Swift used 38% less ready-model time than stock across the same 40 assignments. For Release, Frame and Event, the medians for Swift were 6.7, 15.4 and 55.3 seconds. Stock took 8.1, 20.7 and 104.4 seconds. Variable-loop matched Swift's eight Frame successes in essentially the same total time. On Event it was quickest per attempt at a median of 32.5 seconds, but it committed partial data in six attempts. Against stock, Swift alone passed four task/seed pairs, stock alone passed two, both passed 17 and both failed 17. Eight seeds on each familiar task give a practical selection and limited resolution on small differences in reliability.

**SQLite dispatch now favors DaisyRose.** In the earlier six-seed matched comparison it produced two accepted migrations in 1,600 ready-model seconds. Original base Qwen produced one in 1,835 seconds. Stock Inkling produced one in 795 seconds on this different set of eight seeds. Stock and DaisyRose therefore have almost identical observed ready-model cost per success, with fewer failed submissions per success for DaisyRose. Swift and variable-loop produced no full SQLite result. The original base Qwen recipe remains available to reproduce historical runs. The two-branch Git rung has a distinct Qwen tensor-layout recipe. No Inkling submission qualified to replace it. The two campaigns used different quotas, seed blocks and stopping rules; compare DaisyRose with base within its own queue. [DaisyRose comparison](daisyrose-qualification.md) · [Current ladder selections](../ladder.md)

Variable-loop used 1,314 completed requests, none with separate reasoning text. Swift used 510 and stock 696. Swift submitted cleanly in all 40 attempts, stock in 38 and variable-loop in 33. The checkpoints, drafters, backend versions and reasoning settings differ across these complete serving recipes. Each task's timing includes failed attempts. Reproduce the quota scores from a CPU-only checkout.

```sh
python3 -S examples/whole-workload/score.py results/inkling-overnight-workload.json
```

## Frozen design

This comparison gives three fixed recipes eight matched seeds (19901–19908) on each of the five familiar tasks in the [DaisyRose comparison](daisyrose-qualification.md). The tasks are Release channel, Frame Decoder, Event Importer v12, SQLite migrations v8 and the two-release Git backport. Each recipe has 9,000 seconds on one RTX 4090. The queue keeps testing after a task earns its fourth reviewed success, so all three recipes can encounter the same cases. Admission stops when the next task's ceiling plus 90 seconds for setup would exceed the remaining budget.

| Recipe | Target and serving choices |
| --- | --- |
| Stock Inkling | IQ4_NL, DSpark depth 2, b12966, medium effort |
| Swift-Inkling | IQ4_NL, DSpark depth 7, b13171, medium effort |
| Variable-loop Inkling | Research IQ4_NL checkpoint, three passes, b13171, no drafter, low effort with a server reasoning budget of zero |

All use 32K context and the same sampling parameters. On SQLite and Git the ordinary Worker protocols can send a request-level thinking cap of 2,048 tokens. Two protocol copies omit that override and its deadline adjustment for variable-loop, so its server budget remains effective. The task instructions, test fixtures, tool interfaces and elapsed-time limits match across arms. The five task ceilings are 30, 60, 150, 600 and 720 seconds.

The recipe order is stock, Swift, then variable-loop. Each trial loads the model and warms the public prefix. The Verifier runs the current canonical and behavioral checks on the sealed result. Event also faces the same rejected-insert replay as the earlier comparison. The Maintainer reviews each source change and handoff against the cited observations. An attempt can begin while the previous one awaits review. The workload clock charges elapsed time from the first dispatch and records when both the pilot and outer review have returned. Review is unblinded. Each arm reports time to four accepted results per task if achieved, outstanding quotas otherwise, and the complete fixed-panel record in either case.

Two supplemental Event replays were interrupted after the model result had been sealed. For stock seed 19901 the replay output parent directory was missing. For variable-loop seed 19906 a reporting helper named `select.py` shadowed the standard library. Both resumed on the same sealed submission, with recovery time charged to the original episode. The ready-model measurements exclude these interruptions. All three service sessions recorded successful restoration.

## Failure modes worth carrying forward

The Event task distinguishes a duplicate id from a storage failure on a new id. The latter must propagate and roll back earlier writes from the same import. A candidate can pass the supplied suite, report a duplicate, and silently commit partial data. The separate rejected-insert replay records the exception or returned report, persisted row count, transaction state and preservation of prior work. Source review also found a different failure. Two Swift submissions opened an input file and protected the subsequent store acquisition with `except Exception`. An interruption during that acquisition bypasses explicit cleanup of the file.

The Git task requires calling a third-party writer once and propagating unrelated exceptions unchanged. Variable-loop seed 19903 passed the frozen revision 6 checks. Its legacy service tested a private-looking exception attribute using `is True`. Revision 6 supplies an exception with a string fallback for missing attributes. A post-hoc CPU replay changed just that fallback to the boolean `True`. The submitted service returned status 2. The sealed positive reference propagated the original exception in the same replay. The public one-method writer contract supports rejecting the submission in source review. Its original timed verifier results remain green. The [revision 7 replay](../../examples/checking-backport-verifier/README.md) reproduced the failure on legacy.

Variable-loop sometimes spent its request allowance revisiting work. On variable-loop SQLite seed 19903, Worker made 122 shell calls and four checkpoints. Its last twelve shell calls repeatedly read the planner, engine and supplied tests, and reran the public suite. It exhausted 128 model requests after 281 ready-model seconds with the ledger bug still present. On seed 19905 it delivered source that passed all 68 checks but never submitted a handoff. A harness change aimed at this pattern can be tested on both cases. Recovering a submission and recovering correct code are different outcomes.

The repeated shell reads on SQLite give the existing trace-analysis work a concrete regression case. The 24 attempts across all three Inkling recipes share the same ledger contract, so a future intervention can distinguish learning the invariant from simply getting more time to finalize. [Repeated tool actions](https://github.com/othercriteria/harness-lab/issues/279) · [Reducing repeated work](https://github.com/othercriteria/harness-lab/issues/166)
