# Merging two bundles and implementing a grid transformation

The public task supplies two Git bundles and three examples of an input grid and its expected output. It asks for a merge into `branch1` and a committed `algo.py` implementing a transformation that generalizes to unseen grids. The overlay transfers the entire `/app/repo` directory, including Git history, to the offline verifier. [Pinned upstream task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/merge-diff-arc-agi-task)

The five upstream tests check for a repository, both branch names, a Python module, its callable entry point and its output on held-out grids. An additional read-only audit checks the supplied bundle HEADs against the submitted refs, the merge on the first-parent history of `branch1`, and whether the submitted file matches the blob committed on that branch. Upstream reward and these Git checks are reported separately.

A blind reader solved the public assignment before seeing the private grader. The sealed merge passed all three public examples, all five upstream tests and the Git audit. The official oracle also passed all five upstream tests. Its solution committed the algorithm on `main` and left `branch1` without the second bundle’s history. The independent Git check therefore exposes a difference that matters for the public brief.

To prepare a fresh bulk root and reproduce the oracle, no-op and scripted transfer controls, run:

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" merge-diff-arc-agi-task
```

The initial oracle lost one test because the verifier’s Git process rejected the transferred repository’s ownership. The final verifier image trusts the specific path `/app/repo`. All three controls were rerun before scoring, yielding the expected rewards of 1, 0 and 0 and a valid scripted edit transfer.

## Local results

| Worker recipe | Agent time | Verifier time | Output tokens | Upstream tests | Git audit |
| --- | ---: | ---: | ---: | --- | --- |
| Qwen4 35B, low, MTP2 | 41.0 s | 6.0 s | 6,724 | 5 of 5 | Passed |
| Swift Inkling, medium, DSpark 7 | 33.6 s | 5.9 s | 4,202 | 5 of 5 | Passed |

Each recipe received one warm attempt at seed 23930 with the upstream 900-second ceiling. Both submitted cleanly. Both retained the first bundle’s HEAD on the first-parent history of `branch1`, preserved the second bundle on `branch2`, merged its history into `branch1`, and committed the submitted file there. These same Worker recipes reached repeated output limits on the truncated SQLite task. Together the two tasks illustrate how much the practical result can vary by assignment. This adds a nineteenth distinct model-tested task to the pinned 89-task release, leaving 70 untried. [Panel receipt](../../results/harbor-arc-merge.json) · [Previous 18-task inventory](../../results/harbor-sqlite-recovery.json)

The [follow-up sweep](arc-sweep.md) applied the same checks to 26 more submissions across nine local model recipes and three harnesses.
