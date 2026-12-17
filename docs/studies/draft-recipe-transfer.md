# Do faster draft decoders help Worker finish tasks?

> Study record. Decisions and commands below describe this experiment. See the [working ladder](../ladder.md) for current selections.

Depth seven gave stock Inkling a large short-prefix decode gain in the [replay experiment](draft-decoding-267.md). The ladder answers a different question. Can Worker deliver an accepted artifact or blocker and support its handoff, inside the same ready-model budget? Terminal-Bench 2.1 supplies a separate test with upstream rewards. All tasks here had been tried before. The results inform recipe choices on the reference RTX 4090.

## Frame and the codec pair

| Stock Inkling recipe | Frame fully accepted | Median Frame time, all attempts | Codec pair fully accepted | Total time, eight codec attempts |
| --- | ---: | ---: | ---: | ---: |
| DSpark depth 2, b12966 | 3/3 | 23.0 s | 5/8 | 127.5 s |
| DSpark depth 7, b13171 | 2/3 | 21.3 s | 8/8 | 106.9 s |
| DFlash 2 depth 7, b13171 | 3/3 | 25.3 s | 8/8 | 103.0 s |

The Frame decoder stays on DSpark depth 2. All nine implementations passed. One depth-seven DSpark handoff contradicted itself about calling `finish()` twice. The Frame seeds were 19672–19674, with a 60 s ceiling including verification.

The feasible and infeasible codecs move together to DFlash 2 at depth seven, keeping the 45 s ceiling. We compared the same four seeds on each side, 19670, 19671, 19675 and 19676. All 24 trials reached the correct implementation or blocker. The three failures on the deployed control came from unsupported handoff claims, including an invalid counting inequality in a blocker proof. Feasible times include a separate exhaustive replay. After the first pair of seeds, we froze two additional seeds and a decision rule that compares full results first and total verified time second. Only 3.9 seconds separated the two depth-seven recipes across eight attempts. A different set of seeds could reverse their order.

The Frame and codec comparisons change backend build as well as drafter or depth relative to the incumbent. The two depth-seven recipes share the same build. The reported times exclude model startup, prefix warmup and Maintainer review.

## Tabreport

DaisyRose with embedded MTP at depth two finished both seeds faster than the RANA incumbent. On seed 23201 it earned full acceptance in 155.4 s against RANA's 209.6 s. On seed 23202 it finished in about 191 s against 258.0 s. That submission let write errors escape from caller-supplied stdout, and its handoff claimed 12 added tests when the patch added 22. Both DaisyRose artifacts passed the separate bare-carriage-return CSV replay. RANA keeps the 300 s rung with two fully accepted submissions on these seeds. The earlier Qwen4 screen had one full result in two attempts, with substantially shorter times. [Qwen4 comparison](december-model-intake.md)

We regraded both RANA selection artifacts on the current harness. Each sealed diff and handoff matched its published SHA-256. Both passed all 32 canonical tests, all five behavioral checks and the separate CSV round-trip. The first handoff’s 19 added tests and 40 total, CLI smoke in both formats and later warning-free lazy exports match its evidence. The second’s 16 added tests and 37 total, corrected test expectation and disclosed gap in its own write-error tests also match. This retrospective check validates the two artifacts and their claims. The RANA timings come from the original trials.

Counting the failed attempt gives about 347 verified seconds per accepted artifact and handoff for DaisyRose, against 234 s for RANA. These observed ratios illustrate how a faster recipe can consume more of a fixed acceptance budget. They omit loading and Maintainer time and use only two generation seeds per model. A future sequential comparison can give a suite per-task pass quotas and one cumulative workstation budget. Compare time to fill all quotas, or the remaining deficits when time expires. Fixed-recipe retries, selection informed by outcomes pooled across tasks, and routing informed by each task’s own history can all use the same finish line. [Sequential assignments and retries](https://github.com/othercriteria/harness-lab/issues/217)

The first DaisyRose launch stopped before inference because its 32K profile disagreed with the 24K protocol. A fresh run used a 32K copy with the same 300 s ceiling, 2,048-token thinking cap, seeds and public prefix. The first scored requests reused 4,870 and 4,869 tokens out of 4,874. The preparation failure is recorded separately from the two scored trials.

## Terminal-Bench 2.1

Worker ran the three stock Inkling profiles on the same b13171 backend, at medium effort, in reverse order on the second TeX seed. Each attempt had its own loaded and warmed backend. The model had 750 s for the TeX task. The verifier used the admitted fast preparation and its pinned images. It still reinstalls TeX and recompiles the document. The upstream check therefore takes about a minute even with the faster container startup. Agent and verifier clocks are reported separately. [Original TeX panel](https://github.com/othercriteria/harness-lab/blob/619daa2ac66ac3af14d5cef0e4a4530400c92f0b/examples/harbor-terminus/README.md#overfull-hbox-results)

| Stock Inkling on TeX | Seed 19672, agent / verifier | Seed 19673, agent / verifier | Upstream passes |
| --- | ---: | ---: | ---: |
| DSpark depth 2 | 182.9 / 57.3 s | 118.1 / 55.2 s | 2/2 |
| DSpark depth 7 | 492.3 / 55.7 s | 103.1 / 54.7 s | 0/2 |
| DFlash 2 depth 7 | 86.8 / 55.6 s | 360.1 / 56.2 s | 0/2 |

DSpark depth two made 22 and 29 permitted substitutions, respectively. The layout and editing rules are independent. On seed 19672, DFlash 2 cleared all layout warnings but also changed `an` to `a`, an unlisted substitution. On the second seed DFlash 2 made the same single unauthorized substitution. DSpark depth seven made the article edit on both seeds as well. It also changed a capitalized word on the first and a preposition on the second. Both submissions compiled cleanly. Comparing each word and every intervening byte with the original reproduced the edit failures.

On the Python/C Fibonacci task, both DaisyRose profiles earned upstream reward 1 on seed 19672. With embedded MTP 2 Worker used 55,489 output tokens across 17 requests and 722.9 s of agent time. The plain recipe used 15,288 output tokens across eight requests and 351.9 s. The verifier took 5.9 and 5.8 s respectively. A faster decoder can still yield a longer session when the sampled trajectory uses many more tokens. These recipes also differ in backend build. The frozen rule called for a second seed only on disagreeing upstream rewards.

The upstream verifier checks Fibonacci indices 0, 10 and 42. In an independent offline replay, both Python implementations returned the correct value on all eleven extra indices through 400. The MTP candidate’s C implementation first missed at 93 among the tested indices, the plain one at 94. Both used bounded native integers. This is evidence for passing the benchmark and for a limitation common to the two submitted artifacts.

[Design, per-attempt measures, review and replay receipts](../../results/draft-recipe-transfer.json) · [Whole-workload comparison](../../examples/whole-workload/README.md)
