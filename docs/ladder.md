# Public task ladder

Ceilings are workstation model budgets. They do not measure human effort. Select a task to inspect its public brief.

| Task | Model ceiling | Evidence |
| --- | ---: | --- |
| [Release channel](../tasks/release-channel/public/task.md) | 60 s | [JavaScript pilot and confirmation](release-channel.md) |
| [git-config-backport-smoke-basic](../tasks/git-config-backport-smoke-basic/public/task.md) | 90 s | 5 of 5 reviewed full passes |
| [contract-codec-a](../tasks/contract-codec-a/public/task.md) | 120 s | 2 of 2 reviewed full passes |
| [contract-codec-b](../tasks/contract-codec-b/public/task.md) | 120 s | 2 of 2 reviewed full passes |
| [frame-decoder-focused](../tasks/frame-decoder-focused/public/task.md) | 180 s | 4 of 5 reviewed full passes |
| [event-import-guided-v12](../tasks/event-import-guided-v12/public/task.md) | 300 s | 5 of 5 reviewed full passes |
| [tabreport-diff](../tasks/tabreport-diff/public/task.md) | 450 s | 5 of 5 reviewed full passes |
| [sqlite-migrations-core-guided-v8](../tasks/sqlite-migrations-core-guided-v8/public/task.md) | 600 s | 4 of 5 reviewed full passes |
| [git-config-backport-dual-public-tests](../tasks/git-config-backport-dual-public-tests/public/task.md) | 720 s | 5 of 5 under the original review. [Verifier v6](../examples/checking-backport-verifier/README.md) artifact checks passed on 1 of the same 5 archived submissions |

The eight historical recipe rows retain their original task selection, timing and review qualifications. The two codec rows use the same selected recipe since feasibility is unknown at dispatch. [Workstation recipes](../configs/frontier-practical-recipes-v1.json)

The JavaScript rung was measured separately. It covers the 60-second budget with an authored task. Ten confirmation attempts produced correct code within the ceiling, and seven earned full handoff acceptance. The retired HCAST Markdown task had a published human-effort label. Only the model-time rung carries over.

For the cost of choosing a different recipe on a short task, see the [historical dispatch backtest](dispatch-backtest.md).

## Where grading code belongs

A task grader defines what a correct answer looks like for a particular task or family. Place trusted Python code that makes those decisions in `harness_lab/task_graders/`. For example, the release-channel grader compares values returned by the candidate, and the two tabreport graders check CLI output. Keep the brief, starter files, private cases and reference implementation with their task under `tasks/`.

Shared verification code handles how to obtain and record evidence. The delegated verifier can seal a submission and run a supplied check plan without knowing the task's domain. The behavioral dispatcher selects the checks for each task variant and records their results. [Delegated verifier](../harness_lab/verification/delegated.py) · [Behavioral dispatcher](../harness_lab/verification/behavioral.py)

Trace the task dispatcher and imports before retiring a versioned grader. In the [SQLite grader](../harness_lab/task_graders/sqlite_migrations.py), v2 through v4 use `check_cli`. The v5 and core-guided variants use `check_cli_and_container_validation`, which runs the same CLI checks and then observes how `apply()` handles invalid containers.

For new `sqlite-migrations-core-guided-v8` trials, select `--protocol sqlite-600-32k-ledger-case-v2`. It runs the 32 earlier behavioral checks and compares two real planner calls with the same applied migration. SQLite resolves both `schema_migrations` and `SCHEMA_MIGRATIONS` to the ledger. The planner must report version 1 as applied in both databases. The new protocol allows 128 requests and reserves 30 of its 600 seconds for verification. The December 4 trials used `cli-state-v1`. [Replay and original scores](../results/sqlite-ledger-case-140.json)

The trusted trial runner selects the grader explicitly. List packaged modules in `harness_lab/runtime-files.txt` so frozen runs carry their exact source. [Separately frozen grader bundles](https://github.com/othercriteria/harness-lab/issues/112) are tracked as follow-up work.
