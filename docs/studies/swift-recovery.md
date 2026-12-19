# Can a looping reviewer recover?

A local reviewer recovered from **seven interruptions** and finished a comparison of two implementations that both appeared sound. It eventually submitted the right answer. In a second review the same safeguard got the model moving, but it repeatedly ran identical commands.

## How often did we see this?

We replayed the [Harbor Worker detector](../../examples/harbor-terminus/worker-recovery.md) on the reasoning field of 953 completed responses from 110 earlier Swift Delegate jobs. Of those responses, 34 had at least 8,192 bytes of reasoning. The only two hits were the two [slow review controls](contrast-review.md#could-the-reviewer-say-yes). Both hit a length limit without requesting a tool. In one case the reviewer eventually submitted. Unfinished replies have no complete response to scan. The 69 older packages without a recipe ID all named Qwen profiles.

That history motivated a targeted replay. It gives little information about the value of interrupting Swift during ordinary coding. [Other Inkling traces](../../examples/harbor-terminus/productive-recovery.md) include replies that eventually produced useful tool calls after repeating themselves.

## Same brief, different outcomes

Each of three existing assignments got two fresh jobs at seed 34218 with a 210 s task ceiling including 10 s for verification. Dispatch includes startup and cleanup, with a separate 420 s ceiling. The first requests in each pair differed only in streaming options. Both ran Swift-Inkling IQ4_NL with DSpark 7 and 32K context. The streaming recipe also kept its owned server awake for metrics.

| Review | Blocking v2 dispatch | Streaming v3 dispatch | Interruptions in v3 |
| --- | ---: | ---: | ---: |
| Merged and faulty | 41.9 s, correct split | 41.9 s, correct split | 0 |
| Merged alone | 61.9 s, accepted | 160.9 s, accepted | 2 |
| Two sound versions | 210.0 s, no verdict | 176.0 s, both accepted | 7 |
| **Total** | **313.7 s, 2 verdicts** | **378.8 s, 3 verdicts** | **9** |

The extra verdict came with 65.2 s more dispatch time across this panel. Totals use unrounded measurements. The calculation excludes receiving review and the independent replays.

Both mixed reviews accepted the merged version and rejected the faulty one. All four examples reproduced in isolation. The checker should flag only the literal spelling `unittest.TestCase`. Both reviewers identified the false positives for bare `TestCase` and `foo.TestCase`. The package check verified JSON shape only. The receiving review considered the claims, examples and trace separately.

**Two sound versions.** The first response ran for 123.3 s in blocking mode and reached its 26,580-token limit. Streaming interrupted it at byte 20,089 after 39.1 s. The entire reasoning prefix to that point matched both the fresh blocking run and the original trace byte for byte. The fresh blocking reviewer reached the wall deadline in request 3 and returned no report. The first streaming retry retained 13,075 bytes through one copy of the cycle. The reviewer ran a comparison, then started looping again. Five of the seven retries went straight to a tool. Two were interrupted again. The interrupted requests accounted for 123.9 s of the whole job. The final report gave a loose estimate of the number of probes. The four cited observations contained 28 pair comparisons, with four more in another batch. All agreed.

**Merged alone.** Both reviewers accepted it. The streaming reviewer lost time to two interrupted responses, then to repeated tests. The [offline tool reader](../../examples/harbor-terminus/repeated-actions.md) found one command with the same output six times and another three times. Calls 12 through 15 alternated between the two. After a checkpoint the reviewer ran focused checks, wrote a report and cited evidence supporting acceptance. Abandoning the job at its first loop would have lost both reviews that triggered the detector.

## What to carry forward

Use `apprentice-swift-32k-dspark7-v3` for new Swift reviews. Keep v2 for the blocking comparison. The evidence supports recovery as an operating safeguard. It does not establish a speedup. Even the blocking solo review was about 100 s faster than its historical run. This was one selected task family with one seed, and timing feedback can change subsequent messages.

Worker executed no tools from the nine interrupted replies. Each retry included the warning and the full lead-in through one copy in the native rendered prompt. The owned server was idle on both sides of each measurement. Completed responses reported usage separately. For the two-sound run that meant 5,545 confirmed output tokens plus a conservative debit of 25,001 for interrupted work. Across all 44 streaming requests, the baseline and settlement probes took 1.63 s in total. That measures only the accounting probes. An unavailable or ambiguous counter leaves the full request reservation in place. The launcher clears inherited listener metadata before supplying the current owner. All six jobs passed their cleanup checks.

A useful next test for a local Maintainer is a prospective comparison against an existing base version. State which differences are intended, require an example for any objection and give the reviewer a concrete stopping point when the checks agree. Count supported verdicts and dispatch time together. A model can switch from repeating thoughts to repeating commands.

[Plan, version pins, per-request costs, cuts, replays and receiving judgments](../../results/swift-recovery-399.json) · [Original assignments](../../results/contrast-review-216.json)
