# Could a local Maintainer choose the Worker’s files?

On [a request for deadline tests](https://github.com/othercriteria/harness-lab/issues/413), Swift picked exactly the two files the receiver was willing to let Worker edit. It found the import needed to catch the real exception. It also asked Worker to run a suite that needed most of the missing repository.

The useful review question was **where can each check run with the proposed files?** Giving Worker more of the checkout would have been an expensive way to answer it.

## What the planner knew

Before dispatch, the receiver wrote a minimal assignment, reasons for the boundaries and eight ways to break the allocator. Both job requests include the digest of that record. The planner instead received the issue, a map listing 148 additional Python paths and ten public files selected by the receiver. Those included two neighboring tests, the allocator and its dependencies. This tests selection from a useful shortlist. It leaves finding that shortlist in an unfamiliar repository open.

The planner could inspect these files in an isolated workspace and write only `proposal.json`. A public check validated the fields. The receiver inspected the proposal as data, selected checks independently and used the [usual package boundary](../delegate-preparation.md). Neither local job had the receiving checkout, private checker, credentials or dispatch authority.

| Decision | Local proposal | Receiver action |
| --- | --- | --- |
| Edit | Create `tests/test_reasoning_deadline.py` and register it in `tests/portable.py` | Kept both paths. Checked that the only suite change was one new entry. |
| Read | Allocator, runtime control module, suite selector, neighboring phase test and `pyproject.toml` | Kept the first three. Verified imports in isolation. The phase test was a reasonable style example but needs a missing module to run. Dropping it and the project config saved 6,129 of 13,988 input bytes. |
| Brief | Named the boundaries, metadata and real exception. Asked Worker to report defects even though the rationale excluded reporting. | Passed the brief verbatim, with one paragraph appended about checks and reporting. Left the contradictory rationale out. |
| Verify | Worker runs focused tests and the full suite | Added `-B` to the focused command. Moved the suite to the complete checkout. Kept suite registration and fault checks with the receiver. |

Before dispatch the five proposed files produced 85 suite import errors. Afterward we replayed both checks with the **same Worker submission** overlaid on all five files. All 12 focused tests passed. Suite discovery ran those 12 and still reported 85 errors. Worker also passed in the admitted three-file workspace. A new implementation attempt was unnecessary to test the scope difference.

## What the tests established

The original tests rejected six of eight single changes to the allocator. They missed two.

- **Round instead of floor.** One example gave 75 whole tokens. The other nominally gave 2.5, which also rounds to 2 under Python’s ties-to-even rule. The reviewed case leaves exactly 0.375 seconds after the reserve. At 100 tokens per second and half the time for reasoning, 18.75 distinguishes 18 from 19.
- **Keep a reference to the caller’s policy.** Equality at return time cannot distinguish a copy. The reviewed test changes the caller’s fraction afterward and checks the recorded value again.

Worker separately reported that `now=None` raises `TypeError` while `deadline=None` raises `ValueError`. The live caller supplies `time.monotonic()`. The issue specified no exception contract for a missing clock reading. We dropped the permissive assertion accepting either exception and left production behavior unchanged.

The [reviewed 11 tests](../../tests/test_reasoning_deadline.py) rejected all eight changes, passed on the unchanged allocator and took its combined statement and branch coverage from 37.84% to 100%. All 724 portable tests passed on the complete tree. These selected faults probe specific claims. They cannot establish correctness for all policies.

Both jobs used `apprentice-swift-32k-dspark7-v3` in fresh workspaces. Planning took 32.3 seconds of dispatch and implementation took 48.3 seconds, including startup and cleanup. The 49.8 seconds between jobs included review, preflight, packaging and orchestration. The two sandbox commands accounted for about 0.10 seconds of that gap. We did not time each edit or estimate human attention. Baseline preparation and final acceptance fall outside those intervals. This example gives no estimate of net labor saved.

## Replay the scope comparison

From a clone containing the [base commit](https://github.com/othercriteria/harness-lab/tree/c955e50bcd39b4c87e97a0475284cad32ddaec75), run this at the repository root. It reads Git objects and the [receipt](../../results/scope-405.json), checks the frozen inputs and prints the exact changes. It does not execute the proposed commands or the submitted patch.

```sh
python3 -S - <<'PY'
import hashlib, json, subprocess
from pathlib import Path

r = json.loads(Path("results/scope-405.json").read_bytes())
planner, worker = (r["jobs"][role]["plan"] for role in ("plan", "work"))
def digest(data):
    return hashlib.sha256(data).hexdigest()

def packed(value, suffix=""):
    return (json.dumps(value, indent=2) + suffix).encode()

assert digest(packed(r["baseline"])) == planner["baseline_sha256"]
assert digest(packed(r["proposal"], "\n")) == worker["proposal_sha256"]
files = {"issue.json": packed(planner["issue"], "\n"), "map.json": packed(planner["map"])}
for path, expected in planner["inputs"].items():
    if path not in files:
        files[path] = subprocess.check_output(["git", "show", r["revision"] + ":" + path])
    assert digest(files[path]) == expected
assert {p: digest(files[p]) for p in worker["inputs"]} == worker["inputs"]
assert r["proposal"]["writes"] == worker["writes"] == r["baseline"]["writes"]
assert worker["brief"].startswith(r["proposal"]["brief"])
print("Omitted", sorted(set(r["proposal"]["inputs"]) - worker["inputs"].keys()))
print("Appended", worker["brief"][len(r["proposal"]["brief"]):])
print("Original checks", r["proposal"]["checks"])
for version, checks in r["replays"].items():
    assert checks["original"]["passed"]
    print(version, "undetected", [k for k in r["substitutions"] if checks[k]["passed"]])
PY
```

The receipt also holds the original diff, the independent checker and each source substitution. The replay checks recorded results. The original executions used separate isolated copies for every variant.
