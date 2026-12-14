# Which Inkling recipe can carry the five-task Worker queue?

This comparison gives three fixed recipes eight matched seeds (19901–19908) on each of the five familiar tasks in the [DaisyRose comparison](daisyrose-qualification.md). The tasks are Release channel, Frame Decoder, Event Importer v12, SQLite migrations v8 and the two-release Git backport. Each recipe has 9,000 seconds on one RTX 4090. The queue keeps testing after a task earns its fourth reviewed success, so all three recipes can encounter the same cases. Admission stops when the next task's ceiling plus 90 seconds for setup would exceed the remaining budget.

| Recipe | Target and serving choices |
| --- | --- |
| Stock Inkling | IQ4_NL, DSpark depth 2, b12966, medium effort |
| Swift-Inkling | IQ4_NL, DSpark depth 7, b13171, medium effort |
| Variable-loop Inkling | Research IQ4_NL checkpoint, three passes, b13171, no drafter, low effort with a server reasoning budget of zero |

All use 32K context and the same sampling parameters. On SQLite and Git the ordinary Worker protocols can send a request-level thinking cap of 2,048 tokens. Two protocol copies omit that override and its deadline adjustment for variable-loop, so its server budget remains effective. The task instructions, test fixtures, tool interfaces and elapsed-time limits match across arms. The five task ceilings are 30, 60, 150, 600 and 720 seconds.

The recipe order is stock, Swift, then variable-loop. Each trial loads the model and warms the public prefix. The Verifier runs the current canonical and behavioral checks on the sealed result. Event also faces the same rejected-insert replay as the earlier comparison. The Maintainer reviews each source change and handoff against the cited observations. An attempt can begin while the previous one awaits review. The workload clock charges elapsed time from the first dispatch and records when both the pilot and outer review have returned. Review is unblinded. Each arm reports time to four accepted results per task if achieved, outstanding quotas otherwise, and the complete fixed-panel record in either case.
