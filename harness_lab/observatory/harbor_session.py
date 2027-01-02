"""Bounded, panel-local Harbor controller receipts shared by viewer projections."""

import json

from harness_lab.observatory.server import NAME

MAX_RECEIPT = 256 * 1024


class Unresolved(Exception):
    """Only fixed explanations, never log excerpts, go to the browser."""


def require(condition, reason):
    if not condition:
        raise Unresolved(reason)


def read(path):
    require(not path.is_symlink() and path.is_file(), "Missing or unsafe receipt.")
    with path.open("rb") as stream:
        data = stream.read(MAX_RECEIPT + 1)
    require(len(data) <= MAX_RECEIPT, "Receipt exceeds viewer limit.")
    return data


def receipt(path):
    return json.loads(read(path))


def owned_session(trial):
    sampling = receipt(trial / "sampling.json")
    backend = sampling["backend"]
    label = backend["source"].removeprefix("sessions/").removesuffix("/server.log")
    sessions = trial.parent.parent / "sessions"
    require(
        sampling["schema"] == "harbor-sampling-v1"
        and trial.parent.name == "trials"
        and NAME.fullmatch(label)
        and backend["source"] == f"sessions/{label}/server.log"
        and label not in (".", "..")
        and not sessions.is_symlink()
        and not (sessions / label).is_symlink(),
        "No owned server interval.",
    )
    session = sessions / label
    launch = receipt(session / "launch.json")
    # A resumed Worker batch retains the frozen trial names under a new server.
    if "trial_label" in launch:
        slot = launch["trial_label"]
        require(
            isinstance(slot, str) and NAME.fullmatch(slot)
            and any(
                runner == "worker" and trial.name == f"h79-{task}-{slot}"
                for task, runner in launch["schedule"]
            ),
            "Trial absent from resumed schedule.",
        )
    else:
        require(trial.name.endswith("-" + label), "Trial label mismatch.")
    require(
        launch["profile"] == sampling["profile"]
        and isinstance(launch["profile"], str)
        and launch["profile"],
        "Session profile mismatch.",
    )
    return sampling, session, launch


def startup_exit(trial):
    """Only a lock-only attempt with a matching, closed pair controller qualifies."""
    if any((trial / name).exists() for name in ("config.json", "result.json")):
        return None
    try:
        sampling, session, _ = owned_session(trial)
        config = receipt(trial / "lock.json")
        profile = config["agent"].get("kwargs", {}).get("worker_profile")
        if profile is not None and profile != sampling["profile"]:
            return None
        closed = receipt(session / "server-closed.json")["returncode"]
        code = receipt(session / f"{trial.name}.client-time.json")["returncode"]
    except (
        Unresolved,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
    ):
        return None
    if type(closed) is int and type(code) is int and code != 0:
        return code
    return None
