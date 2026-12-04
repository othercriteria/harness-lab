"""Rebuild the model-visible maintenance workspaces offline in a fresh directory."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from harness_lab.delegation.artifacts import create_snapshot
from harness_lab.delegation.package import public_contract_id, task_text


def verify(actual, expected, label):
    if actual != expected:
        raise ValueError(f"Identity mismatch for {label}: expected {expected}, got {actual}")


def prepare(output, name, case, revision):
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp)
        for path, expected in case["read_only_inputs"].items():
            if path == "test_public.py":
                data = (HERE / name / path).read_bytes()
            else:
                data = subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT)
            verify(hashlib.sha256(data).hexdigest(), expected, path)
            target = source / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            target.chmod(0o644)
        create_snapshot(source, list(case["read_only_inputs"]), case["writable_paths"], output)
    snapshot = json.loads((output / "snapshot.json").read_bytes())
    verify(snapshot["snapshot_id"], case["snapshot_id"], "snapshot")
    brief = (HERE / name / "brief.md").read_bytes()
    verify(hashlib.sha256(brief).hexdigest(), case["brief_sha256"], "brief")
    contract = public_contract_id(snapshot["snapshot_id"], brief.decode())
    verify(contract, case["public_contract_sha256"], "public contract")
    task = task_text(brief.decode(), snapshot).encode()
    verify(hashlib.sha256(task).hexdigest(), case["model_visible_task_sha256"], "task.md")
    (output / "public/task.md").write_bytes(task)
    print(f"{name}: {output / 'public'} (snapshot {snapshot['snapshot_id']})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the two assignments")
    args = parser.parse_args()
    identities = json.loads((HERE / "identities.json").read_bytes())
    freeze = (HERE / "freeze.json").read_bytes()
    verify(hashlib.sha256(freeze).hexdigest(), identities["stage_one_freeze_sha256"], "stage-one freeze")
    args.output.mkdir(exist_ok=False)
    for name, case in identities["cases"].items():
        prepare(args.output / name, name, case, identities["base_revision"])
