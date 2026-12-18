"""Prepare a first read and bind one sealed response to its visible input."""

import json
from importlib import import_module
from pathlib import Path

from harness_lab.delegation.artifacts import digest, encoded

from .check import decision_conditions

validate = import_module(".check_first", __package__).validate
HERE = Path(__file__).resolve().parent


def project(files, *, withheld, menu):
    """Only the assignment, selected candidate files and check descriptions cross."""
    if (
        not menu
        or "none" in menu
        or not all(
            isinstance(k, str) and k and isinstance(v, str) and v
            for k, v in menu.items()
        )
    ):
        raise ValueError("Expected named observations with public descriptions")
    visible = {
        name: data for name, data in files.items() if name.startswith("candidate/")
    }
    for name in withheld:
        del visible[name]
    visible["assignment.md"] = files["assignment.md"]
    visible["menu.json"] = encoded(menu)
    return visible


def binding(visible):
    """Different reports can share a first read only on the same visible bytes."""
    return digest(encoded({k: digest(v) for k, v in visible.items()}))


def resume(files, *, withheld, menu, expected_binding, response, observations):
    """Use trusted preselected data only. No path or command comes from a model."""
    visible = project(files, withheld=withheld, menu=menu)
    if binding(visible) != expected_binding:
        raise ValueError("First read concerns different evidence")
    first = validate(response, menu)
    if set(observations) != set(menu):
        raise ValueError("Observation menu mismatch")
    key = first["request"]
    prior = {
        "first": first,
        "observation": None if key == "none" else observations[key],
    }
    if "prior.json" in files:
        raise ValueError("Unexpected prior opinion")
    return files | {"prior.json": json.dumps(prior, indent=2).encode() + b"\n"}


def prepare_step(directory, files, *, case, recipe, reason, menu=None):
    """Build one half of a two-stage replay for ordinary Delegate registration."""
    from harness_lab.delegation.artifacts import create_snapshot, relative_path
    from harness_lab.delegation.contract import (
        public_contract_id,
        validate_public_scope,
        validate_specification,
    )

    first = menu is not None
    if first and files.get("menu.json") != encoded(menu):
        raise ValueError("Public menu differs from the check")
    if not first and "prior.json" not in files:
        raise ValueError("Missing first read")
    directory.mkdir(mode=0o700)
    inputs = directory / "inputs"
    inputs.mkdir()
    for name, data in files.items():
        p = inputs / relative_path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    writes = ["first.json" if first else "decision.json"]
    names = sorted(files)
    snapshot = create_snapshot(inputs, names, writes, directory / "source")
    brief = (
        (HERE / "first.md").read_text()
        if first
        else ((HERE / "resume.md").read_text() + "\n" + (HERE / "brief.md").read_text())
    )
    packet = directory / "packet.json"
    packet.write_bytes(encoded(menu if first else {"inputs": names, "case": case}))
    checker = HERE / ("check_first.py" if first else "check.py")
    conditions = {} if first else decision_conditions(case)
    spec = {
        "public_conditions": conditions,
        "label": f"Maintainer {'first read' if first else 'return'} {case}",
        "brief": brief,
        "recipe_id": recipe,
        "input_files": names,
        "allowed_write_paths": writes,
        "task_seconds": 75,
        "verification_seconds": 5,
        "checks": [
            {
                "name": "first read shape"
                if first
                else "decision shape and cited paths",
                "argv": ["/bin/python3", "-IBS", "/evaluation/check.py"],
                "timeout": 5,
            }
        ],
        "check_files": {"check.py": str(checker), "packet.json": str(packet.resolve())},
        "admission": {
            "mode": "outer_only_experimental",
            "approved": True,
            "public_contract_sha256": public_contract_id(
                snapshot["snapshot_id"], brief, public_conditions=conditions
            ),
            "reason": reason,
        },
    }
    _, condition = validate_specification(spec)
    validate_public_scope(spec, snapshot, condition)
    (directory / "spec.json").write_text(json.dumps(spec, indent=2) + "\n")
    return spec
