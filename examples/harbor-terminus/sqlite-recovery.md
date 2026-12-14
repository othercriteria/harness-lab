# Recovering rows from a truncated SQLite database

The public task gives the agent a damaged database and asks it to recover as many rows as possible in a JSON file. This is a small artifact with a useful distinction between receiving upstream credit and recovering everything the input supports. The Lab pinned the upstream image, exposed its original input, and transferred only the submitted JSON to the separate verifier. [Upstream task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/sqlite-db-truncate)

A blind reader received only the brief and database. Before seeing the upstream tests, the reader identified ten complete records on the surviving page and sealed a submission. The unmodified upstream assertions accepted it. The benchmark also accepted its own oracle output, which contained eight of those records. Its test requires seven distinct matches among eight expected pairs and permits extras. We scored model artifacts both ways. The supplemental check compares the full collection of word and numeric value pairs with the blind submission, ignoring order and counting duplicates. The evidence establishes what is recoverable from this file. The original database could have contained other pages.

To prepare this task and run the three CPU controls from the dev shell, choose a fresh bulk directory and run:

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" sqlite-db-truncate
```

The oracle scored one. The unchanged workspace and scripted Worker both scored zero, and the scripted Worker's edit reached the verifier. The four live attempts used seed 23920, a warm local endpoint, and the task's 900-second agent and verifier limits. Each timing below covers the Harbor agent phase.

| Local recipe | Harness | Agent seconds | Upstream reward | JSON artifact |
| --- | --- | ---: | ---: | --- |
| Qwen4 35B, low, MTP2 | Worker | 379 | 0 | Absent |
| Swift Inkling, medium, DSpark 7 | Worker | 459 | 0 | Absent |
| Stock Inkling, low, DSpark 2 | Worker | 900 | 0 | Absent |
| Stock Inkling, low, DSpark 2 | Terminus-2 | 900 | 0 | Absent |

Terminus-2 logged two output-length cutoffs and returned to shell commands before its 900-second deadline. All four attempts received valid verifier results, with verifier phases between 5.6 and 5.7 seconds. The shared seed provides a single observation for each configuration. These runs establish an unsolved case for the Lab and leave the relative reliability of the recipes open.

Qwen4/Worker made four shell calls, including a successful byte dump. Each of its next three responses consumed over 26,000 output tokens and ended at the length limit without a tool call. Worker stopped on the third format failure. Swift Inkling/Worker used Python to inspect cell offsets and made it through a checkpoint before the same failure, with over 21,000 tokens in each of its final three responses. The trajectories show a specific opportunity for recovery after a length cutoff on a turn that's already produced enough information to run a small probe. Simply increasing the total trial ceiling would not have extended either attempt.

Stock Inkling/Worker took more actions. Its trace includes 59 tool requests, four context resets and two retained-prefix reasoning-loop interventions. Across resets it repeatedly rediscovered the input and re-examined the page offsets. The task timed out with no submitted file. Harbor has no final output-token total for this run.

## Benchmark coverage

This was the Lab's eighteenth distinct model-tested task in the pinned 89-task Terminal-Bench 2.1 release, leaving 71 untried. The count includes failed model attempts and excludes scripted controls and verifier-only replays. The separately tested Harbor Hub package `layout-config-recreation2` falls outside this release. The receipt lists one trial and panel per counted task. [Panel receipt and task inventory](../../results/harbor-sqlite-recovery.json)

## Cutoff repair replay

Worker’s format repair told Qwen4 and Swift Inkling that no tool call had executed. It omitted the output-limit stop reason. We replayed each model’s first decision after that cutoff at seeds 23920 and 23921, with the original message and with a sentence naming the limit and suggesting one small probe. All eight responses consumed the full 4,096-token allowance without returning a tool call. This gives no evidence for adopting the reminder at this budget. Live retries previously allowed over 21,000 tokens, so the replay measures early recovery only. [Replay receipt](../../results/sqlite-cutoff-replay.json)

The closest existing proposal for the stock Inkling trajectory is to preserve an exploratory program across turns. All 49 of its tool commands containing `python` used an inline program. A saved decoder with a one-record check could carry a tested result across a reset and leave an incremental artifact. That hypothesis remains untested here. None of the three Worker traces contained successive identical commands with identical returned observations, and none requested an extended shell timeout. The exact-action and long-check reminders therefore have little purchase on these particular decisions. [Exploratory helpers #166](https://github.com/othercriteria/harness-lab/issues/166) · [Repeated actions #279](https://github.com/othercriteria/harness-lab/issues/279) · [Deliverable reminders #277](https://github.com/othercriteria/harness-lab/issues/277)
