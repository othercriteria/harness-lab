# Replaying Event v13 ownership checks

In the project dev shell on a host with the Lab’s sandbox runtime, run the published reference against the frozen canonical suite and the new behavioral verifier. Supply a fresh output directory. This CPU-only replay writes a receipt for each case.

```sh
.venv/bin/python examples/checking-event-verifier/replay.py /tmp/event-ownership-reference
```

The `event-ownership-v2` revision retains all ten `cli-state-v1` behavioral checks and adds three independent sandbox calls. The driver injects a synchronous `SystemExit` into an explicit constructor commit, the input file’s close, or the store connection’s close. It reports actual resource state and whether the injection ran. The outer grader decides the verdict. A constructor may succeed without an explicit commit. Either acquisition order and either cleanup order are valid, and the CLI may handle or propagate the close exception. The two CLI probes require observed resources and injection. Missing observations remain visible in the receipts.

| Sealed implementations | Count | v13 canonical | Original 10 behavioral | Revised 13 behavioral | Canonical + revised behavioral |
| --- | ---: | ---: | ---: | ---: | ---: |
| v13 reference and two blind submissions | 3 | 3 | 3 | 3 | 3 |
| Reference without an explicit setup commit | 1 | 1 | 1 | 1 | 1 |
| Earlier RANA 5/5 on v12 | 5 | 0 | 5 | 0 | 0 |
| Archived 150 s Inkling on v12 | 3 | 0 | 3 | 1 | 0 |
| New v13 comparison, all recipes and ceilings | 14 | 10 | 11 | 3 | 3 |

All five archived RANA implementations in the historical 300 s confirmation still pass the original behavioral checks. All five propagate the injected constructor exception with their connection open. One also skips the database close following an interrupted file close. Their historical 5/5 was earned under v12.

Across the 14 new v13 submissions, ten passed both original timed test gates, including one snapshot left at the agent deadline. Three pass both revised gates. Those three match the three artifacts accepted at source review, and one of them still has an inaccurate handoff. The revised behavioral phase alone took 3.6–4.0 s per archived v13 workspace in this CPU replay. [Source digests and per-case observations](../../results/event-ownership-verifier-195.json) · [Original v13 timed comparison](../../docs/studies/event-importer-v13.md)

The task brief, starter, canonical tests, earlier protocols and recorded scores keep their frozen identities. For a new 150 s Inkling run on Event v13, select `event-150-ownership-v2` in the ordinary pilot launcher. The earlier timed panel used the original behavioral gate. These CPU replays retain its original timings and handoff reviews. [Runnable protocol](../../configs/protocols/event-150-ownership-v2.json)

These probes cover the standard Python SQLite connection, ordinary file and descriptor APIs, and synchronous exceptions. Resource observations originate inside the isolated submission process. Alternative runtimes or APIs that evade observation need their own evidence. Handoff claims still require separate review, even when all 13 behavioral checks pass.
