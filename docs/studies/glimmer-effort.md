# Does faster generation still pay after review?

**Try low effort when the recipient can name the checks that matter.** On three historical maintenance jobs, both Glimmer settings delivered three acceptable proposals. Low saved 40 seconds of dispatch time, about 13 seconds per job. On the refactor, medium wrote a test that protected the optimization itself. I would keep medium for that kind of work when the Worker must decide which regressions matter.

These are choices for the next few assignments on this workstation. Each comparison has just one matched seed. The [January screen](january-worker-screen.md) also found that faster delivery could come with narrower tests.

## What the receiver got

| Assignment | Low dispatch | Medium dispatch | New faults caught, low | New faults caught, medium |
| --- | ---: | ---: | ---: | ---: |
| [Spacing CLI](https://github.com/othercriteria/harness-lab/issues/414) | 25.0 s | 34.9 s | 2 of 3 | 2 of 3 |
| [Workload accounting tests](https://github.com/othercriteria/harness-lab/issues/416) | 29.9 s | 41.0 s | 10 of 10 | 10 of 10 |
| [Digest refactor](https://github.com/othercriteria/harness-lab/issues/415) | 34.0 s | 53.1 s | 2 of 3 | 3 of 3 |
| Total | 88.9 s | 128.9 s | 14 of 16 | 15 of 16 |

**Spacing.** Both patches passed the independent CLI check on clean and failing trees. Both test suites caught incorrect line numbers and fenced code appearing as prose. Neither caught disabling the CLI while keeping its helpers working. The independent check was doing real work here.

**Accounting.** The brief enumerated important cases, including a late acceptance that remains visible but earns no credit. Low wrote 12 tests and medium wrote seven. Both suites caught all ten faults, including a change that incorrectly rejected a verdict exactly at the deadline.

**Digest.** Both patches computed each text preview once. An independent check matched 30 ordered serializations against the old implementation and counted the helper calls. Low tested the case where an escaped quote takes the encoded string from 255 to 257 bytes. Medium tested a prefix that fits exactly in 256 bytes. Only medium caught a limit reduced to 255. Both caught a limit raised to 257 and an extra character dropped by the sizing search.

The handoffs distinguished the focused runs from the receiver's outstanding checks. One medium citation on the digest needed a second look. The cited arithmetic printed the extended quote case at 257 bytes. The passing test cited elsewhere in the same handoff established the 256-byte prefix. I accepted the claim on that combined evidence.

## Count the receiver's work

Low used 6,833 generated tokens against 11,227 and added 310 lines against 428. Time with the server ready, including verification, fell from 102.5 to 61.5 seconds. Each dispatch started a fresh server and included loading, verification and cleanup. The six jobs ran serially with no competing queue, retries or switches between model weights.

Charge each job the full planned 90 seconds for a single review of scope, source, checks and cited claims. Include the separate digest comparison at about 0.3 seconds per arm. The resulting cost for three accepted proposals was **359.2 seconds at low and 399.2 at medium**, a saving of 10%. This is a budget calculation. Actual human review time was unmeasured. An extra 40 seconds of receiver work across the low submissions would erase the saving. No proposal needed repair for these briefs. These were replays and none was applied.

## How the comparison was bounded

The [receipt](../../results/glimmer-effort-583.json) records the briefs, snapshot and package identities, seeds, substitutions, decisions and clocks. We paired `apprentice-glimmer15-32k-low-dflash7-v1` with `apprentice-glimmer15-32k-medium-dflash7-v1` from the [Delegate catalog](../../configs/delegate-recipes-v1.json). Both used Muse Glimmer 1.5 INT4, DFlash 2 depth seven, llama.cpp `b13494`, 32,768 tokens and the same Worker policy. The sole server setting changed was template reasoning effort. Each job had 240 seconds including 15 reserved for verification. We varied which arm went first. File cache warmth was uncontrolled.

The outer reviewer knew the recipes. All six completed cleanly, stayed within scope, passed their registered checks and received a source and handoff decision before the fault runs. Earlier work informed fault selection. The probes were frozen before dispatch and withheld from the Workers. We reserved a second seed for a split decision or a gap of at least two detections on a task. Neither occurred. A single missed fault can still matter more than several easy detections.

We reran intact suites and then changed one thing at a time in isolated copies. Of 18 planned faults, the starter digest suite already caught counting raw characters. A spacing probe used the checkout root with temporary paths and raised its own exception. We excluded both from the new-detection counts. The diagnostic replays cost about 4.6 and 4.8 seconds outside the acceptance path.

Two **post hoc** checks stay separate. With the synthetic root corrected both suites caught omitted example findings. When we restored the redundant sizing call, medium's test saw eight calls instead of four. Low's ten tests still passed. Ask explicitly for a check of the property that motivated a refactor when preserving output alone would miss its reversal.
