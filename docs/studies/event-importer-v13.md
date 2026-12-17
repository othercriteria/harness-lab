# Event importer ownership

> Study record. Decisions and commands below describe this experiment. See the [working ladder](../ladder.md) for current selections.

Event v13 stays diagnostic. The working ladder retains its 150 s v12 selection under its original qualification. The comparison used a familiar development fixture on the reference workstation. In the initial four-recipe comparison, no recipe reached the predeclared threshold of two full results on three matched seeds at 150 s. Reliability on fresh tasks remains unmeasured.

## What the revision tests

A SQLite connection can open successfully and then fail during schema setup, before the caller receives an `EventStore`. The constructor owns that live connection. The CLI has a second ownership boundary. Once it has both an input file and a store, it must attempt both cleanups even if the first one raises. Borrowed stdin stays open.

Two blind implementations and the revised reference passed 28 canonical tests and ten external behavioral checks. The v12 reference and three archived Inkling submissions all fail the new constructor regression. Their original scores still describe the v12 fixture. [Public brief](../../tasks/event-import-guided-v13/public/task.md) · [Admission and isolated replays](../../results/event-v13-admission-024.json)

## Recipe comparison

| Recipe | Ceiling | Trials | Both test gates | Timed passes | Accepted artifacts | Full results | Ready-model range |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Inkling 2 Mini, medium | 150 s | 3 | 1 | 1 | 0 | 0 | 124.1–141.0 s |
| RANA | 150 s | 3 | 2 | 2 | 1 | 1 | 124.5–141.0 s |
| Inkling 2 Mini, low | 150 s | 3 | 3 | 3 | 0 | 0 | 70.6–84.1 s |
| Base Qwen3.8-27B, RANA tensor layout | 150 s | 3 | 2 | 1 | 1 | 0 | 140.4–141.0 s |
| Base Qwen3.8-27B, RANA tensor layout | 300 s | 2 | 2 | 2 | 1 | 1 | 268.3–287.3 s |

All four 150 s recipes used seeds 23401–23403, a matched warm first request and a 12 s verification reserve. Inkling used 32K context. Both Qwen-family profiles used 24K context and a 2,048-token thinking cap. The predeclared 300 s diagnostic used two fresh seeds for a Qwen-family recipe only if it had fewer than two raw passes and at least one deadline at 150 s. Those attempts are reported separately from the selection screen.

A timed pass includes clean completion and the canonical and external checks. The artifact column assesses the original workspace, including work left at timeout. A full result also requires an accurate handoff and a clean, in-budget submission. Ready-model time includes timed verification. Model load, warmup, teardown and outer review have separate clocks. [Per-trial times, source and handoff findings](../../results/event-v13-comparison-024.json)

## Where review changed the result

One medium-effort Inkling submission (seed 23401) passed every timed check. Its CLI attempted the two cleanups in sequence and caught `Exception` around each. A `SystemExit` from the first close skipped the second, although its handoff claimed cleanup on every path. The frozen tests inject an `OSError` at close, which the implementation handles.

The post-hoc diagnostic replayed both directions on each sealed workspace in the isolated evaluator, substituting `SystemExit` for the injected `OSError` in the supplied file-close and private store-close tests. The reference and both blind solutions passed both directions. Another Inkling submission used `ExitStack` correctly but caught only `Exception` around initialization. In a separate isolated replay, its explicit constructor commit raised `SystemExit` and left the acquired connection open. For this check, the existing conditional commit test used `SystemExit` in place of `OperationalError`. The reference and both blind implementations passed. A successful diagnostic alone does not establish that an incomplete artifact can perform an import.

Low-effort Inkling passed both timed suites on all three attempts in 70.6–84.1 s. All three artifacts missed at least one of these ownership obligations. RANA produced a fully accepted artifact at 134.9 s on the first seed. Base Qwen provided a different example on seed 23402. Its implementation met the contract, but its handoff said database-open failures return exit 2 with a one-line diagnostic. The CLI lets SQLite’s exception propagate. The contract leaves that behavior open, so the artifact passed and the handoff failed. The per-trial receipt preserves both the timed data and the later diagnostics. [Versioned verifier and replay of the sealed workspaces](../../examples/checking-event-verifier/README.md)

Qwen4 subsequently earned one fully reviewed result on the same three seeds with the strengthened ownership verifier. Two submissions classified an unrelated SQLite write rejection as a duplicate. One of those passed both timed test suites. [Qwen4 source review and isolated diagnostic](december-model-intake.md#qwen4-on-the-longer-ladder-tasks)
