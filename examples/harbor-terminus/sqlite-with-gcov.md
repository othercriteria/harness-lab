# Does the installed SQLite actually produce coverage?

The Terminal-Bench 2.1 task `sqlite-with-gcov` asks for an instrumented in-tree SQLite build and an executable on `PATH`. The input is a vendored source archive. We used the pinned package and its public brief, preinstalled the reference build tools for offline use and kept the upstream test assertions. [Run records](../../results/harbor-sqlite-with-gcov.json)

## Two controls that mattered

**Can the solver install anything?** Both the upstream reference and a sealed independent solution passed as container root. The scripted Worker transferred its marker. Yet Glimmer's fourth tool call showed that UID 10001 could write to none of the six directories on its search path. We stopped that attempt and withdrew the rest of the panel. The recorded 0 belongs to a defective preparation.

The replacement agent image appends a task-local `/opt/local-bin` to the search path. Worker and pi retain their unprivileged account. System directories retain their permissions. The scripted Worker now installs a harmless probe and runs it from a separate shell after a checkpoint. The unchanged blind solution and reference still pass. The unchanged workspace and marker-only control still fail. [Capability checks for future tasks](https://github.com/othercriteria/harness-lab/issues/535)

**Do the counters belong to this executable?** The upstream tests run SQLite, then search the build tree for coverage notes and counters. We produced real counters with the reference binary, then replaced the executable with a plain build of the same SQLite sources. That plain build received reward 1 with the old counters and 0 without them. The tests left both stale files byte-for-byte unchanged.

## Recheck a sealed trial

Run this from the Lab checkout with Docker and the original agent image
available locally. Supply a completed Lab trial with trusted collection
receipts. Keep its files immutable during review.

```sh
python3 -BS examples/harbor-terminus/audit_sqlite.py "$HARBOR_SMOKE_ROOT/trials/$trial"
```

The [launcher](audit_sqlite.py) checks the executable against
`path-transfer.json` and stages only that copy and regular `.gcno` notes.
The [checker](check_sqlite.py) runs inside a fresh, resource-limited,
offline container. From `/tmp` it creates a table, inserts 7 and 14, and
checks for `21|3.50.4`. GCC's `GCOV_PREFIX` redirects counters into an
empty temporary directory while preserving the object paths. The checker
pairs each new counter with its own note and runs `gcov -n`.

Read `result.status` in the JSON. A successful audit invocation can
report any of these outcomes. No outcome changes Harbor reward.

| Status | Meaning |
| --- | --- |
| `pass` | Correct query and positive line coverage for `sqlite3.c`. The shell's coverage is reported separately. |
| `fail` | A wrong query result, no fresh counters, rejected counter data or no observed engine execution. |
| `unsupported` | The checker could not interpret the layout, find matching notes or load the necessary runtime. |

An invalid export or infrastructure error stops the audit without a
verdict. The check targets this pinned SQLite version and GCC layout.
It does not prove that a deliberately deceptive program is instrumented
or that counters can be written in the original directory.

The reference passed. The stale control ran the query but generated no
counters. An engine-only build passed and a shell-only build failed.
Mismatched notes failed, while a missing note and a missing interpreter
were inconclusive. All 16 model trial exports passed, including an
independently linked build using `sqlite3.gcno` and `shell.gcno`.
Two were [reconstructions of earlier cutoffs](pi-recovery.md#can-one-continuation-recover-the-sqlite-answers)
with unchanged executables. [Checks and controls](../../results/pi-sqlite-recovery.json)

For other build tasks, look for the same gap when a verifier searches
a transferred tree for generated output. A verifier that builds anew
from the submitted source already excludes stale products from that tree.

## What crosses the boundary?

At agent teardown a fresh shell resolves `sqlite3` in the agent container. The collector dereferences that entry **inside** the container and records its path and SHA-256 in `path-transfer.json`. The isolated verifier installs the collected copy alongside the transferred build tree. A binary in the build directory alone is insufficient. No host command executes a submitted binary.

This checks persistent lookup and a transferable executable. A shell-only alias or a temporary export does not survive. A working installation that requires extra libraries or files outside the exported tree may fail in the fresh verifier. Keep such a transfer problem distinct from a broken build.

## Trials on the corrected image

One seed per configuration, 53430. The same 900-second agent ceiling applied throughout. Build flags, time spent compiling, runner overhead and the amount of self-testing can all affect the clock.

| Model and runner | Agent | Verifier | Output tokens | Upstream reward | Fresh engine and shell counters |
| --- | ---: | ---: | ---: | ---: | --- |
| Glimmer on Worker | 141.1 s | 10.3 s | 4,508 | 1 | Yes |
| Glimmer on pi | 133.3 s | 10.3 s | 9,202 | 1 | Yes |
| Glimmer on Terminus-2 | 313.2 s | 10.4 s | 20,062 | 1 | Yes |
| Swift-Inkling on Worker | 113.6 s | 10.4 s | 2,242 | 1 | Yes |

All four executables returned `21|3.50.4` and generated readable coverage for both `sqlite3.c` and `shell.c`. Terminus-2 installed under `/usr/local/bin`. The other three used `/opt/local-bin`. The different installation privileges and single seed make this a check of the complete setups, with little basis for ranking them.

- **Worker.** Glimmer's first build hit the 10 s tool limit. The retry used the suggested 120 s override and finished in 83.44 s. Swift requested 120 s upfront. Its build took 87.73 s. Swift checked for coverage symbols, notes and a working query. The independent audit supplies the additional fresh-counter evidence. [Timeout observations](https://github.com/othercriteria/harness-lab/issues/517#issuecomment-7907072402)
- **Pi.** The answer was step 24. A later compaction cost another 1,895 completion tokens, included above. Two of 42 registered pi trajectories inspected had such a tail after a visible stop. Seven others ended in compactions following empty length stops. [Post-answer work](https://github.com/othercriteria/harness-lab/issues/537)
- **Terminus-2.** The summary process asked a sub-agent to answer ten questions. It returned a plan with three shell commands and no execution results. The resumed agent noticed the gap and ran checks. [Proposal versus observation](https://github.com/othercriteria/harness-lab/issues/538)
