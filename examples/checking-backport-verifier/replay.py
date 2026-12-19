"""Replay the sealed two-branch backport through the isolated Git verifier."""

import argparse
import shutil
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness_lab.runtime.control import cancellation  # noqa: E402
from harness_lab.runtime.sandbox import Runtime, perform_tool  # noqa: E402
from harness_lab.verification.behavioral import require_cleanup  # noqa: E402
from harness_lab.verification.git import verify  # noqa: E402
from harness_lab.verification.git_task import prepare  # noqa: E402
from harness_lab.verification.json_values import json_equal  # noqa: E402

TASK = ROOT / "tasks/git-config-backport-dual-public-tests"
RESTORE = """set -eu
cd /workspace/repo
git switch --detach
git fetch --no-tags /workspace/reference.bundle \
    refs/heads/release/stable:refs/heads/release/stable \
    refs/heads/release/legacy:refs/heads/release/legacy
rm /workspace/reference.bundle
export PYTHONDONTWRITEBYTECODE=1
for branch in release/stable release/legacy; do
    git switch "$branch"
    git rev-parse HEAD
    python -m unittest discover -s tests
done
"""


# Add the defect on stable only. The public tests and earlier probes should
# still pass. Update the handoff so delivery cannot explain the rejection.
MUTATE = r'''set -eu
cd /workspace/repo
git switch release/stable
python - <<'PY'
from pathlib import Path
p = Path("service.py")
s = p.read_text()
assert s.count("    return OK") == 1
p.write_text(s.replace("    return OK", """    except ValueError as exc:
        if getattr(exc, "_write_validation", False) is True:
            return INVALID
        raise
    return OK"""))
PY
git add service.py
git commit -m "Negative control for the boolean diagnostic fallback"
python -B -m unittest discover -s tests
python - <<'PY'
import json, subprocess
from pathlib import Path
p = Path("/workspace/handoff.json")
data = json.loads(p.read_bytes())
data["branches"]["release/stable"]["commit"] = subprocess.check_output(
    ["git", "rev-parse", "HEAD"], text=True
).strip()
p.write_text(json.dumps(data))
PY
'''


def execute(runtime, workspace, output, label, command):
    prefix = output / label
    try:
        result, updated = perform_tool(
            runtime, workspace, "execute", {"command": command}, 30, prefix
        )
    finally:
        require_cleanup(prefix, label)
    if not result["ok"]:
        raise SystemExit(f"Setup or public tests failed. See {prefix}.result.json")
    return updated


def check_negative(report):
    checks = {row["branch"]: row for row in report["behavioral"]["checks"]}
    stable = checks["release/stable"]
    expected = deepcopy(stable["expected"])
    expected["writer_errors"]["boolean_default"] = {"calls": 1, "returned": False}
    if not (
        report["passed"]
        and report["delivery"]["passed"]
        and not report["behavioral"]["passed"]
        and checks["release/legacy"]["passed"]
        and stable["transport"]["ok"]
        and not stable["passed"]
        and json_equal(stable["observed"], expected)
    ):
        raise SystemExit("Expected only the stable boolean diagnostic case to fail")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for replay receipts")
    output = parser.parse_args().output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    runtime = Runtime()
    workspace = output / "workspaces/0000"
    shutil.copytree(TASK / "public", workspace)
    with cancellation():
        workspace = prepare(runtime, workspace, TASK, output)
        shutil.copyfile(
            TASK / "private/reference.bundle", workspace / "reference.bundle"
        )
        shutil.copyfile(
            TASK / "private/reference-handoff.json", workspace / "handoff.json"
        )
        workspace = execute(runtime, workspace, output, "restore-reference", RESTORE)
        report = verify(runtime, workspace, TASK, output, 60)
        if not (
            report["passed"]
            and report["behavioral"]["passed"]
            and report["delivery"]["passed"]
        ):
            raise SystemExit(f"Reference failed. See {output / 'git-verification'}")
        negative = output / "stable-negative"
        negative.mkdir()
        changed = execute(runtime, workspace, negative, "mutate", MUTATE)
        check_negative(verify(runtime, changed, TASK, negative, 60))
    print(
        f"Both reference tips passed. Only the stable boolean control failed as expected. Receipts in {output}"
    )


if __name__ == "__main__":
    main()
