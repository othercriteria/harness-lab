"""Inspect or stop one scored Harbor Worker. Operates on trusted host receipts only."""

import argparse
import fcntl
import hashlib
import http.client
import json
import os
import socket
import threading
import uuid
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from harness_lab.runtime.control import MaintainerStop


def now():
    return datetime.now(UTC).isoformat()


def publish(path, record):
    """Readers never see a partial request. First writer wins, including on retry."""
    with NamedTemporaryFile(dir=path.parent, mode="w") as stream:
        json.dump(record, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
        with suppress(FileExistsError):
            os.link(stream.name, path)
    return json.loads(path.read_bytes())


def request_path(root, attempt):
    return root / f"maintainer-request-{attempt}.json"


def inspect_attempt(trial, *, attempt=None, by=None, reason=None):
    root = trial / "agent/worker"
    if any(path.is_symlink() for path in (trial, root.parent, root)):
        raise ValueError("Use the original trial directory")
    path = root / "maintainer.json"
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW)) as stream:
        info = json.load(stream)
        token = info["attempt"]
        if uuid.UUID(token).hex != token or info["trial"] != trial.name:
            raise ValueError("Wrong trial identity")
        if attempt is not None and attempt != token:
            raise ValueError("Stale attempt ID")
        try:
            fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
            active = False
        except BlockingIOError:
            active = True
        outcome = root / "outcome.json"
        result = trial / "result.json"
        active = active and not outcome.exists() and not result.exists()
        request = request_path(root, token)
        requested = None
        if request.exists():
            requested = json.loads(request.read_bytes())
        elif active and attempt is not None:
            requested = publish(
                request,
                {
                    **info,
                    "by": label(by, 80),
                    "uid": os.getuid(),
                    "reason": label(reason, 512),
                    "requested_at": now(),
                },
            )
        state = "requested" if requested else "active"
        if not active:
            state = "closed"
            if outcome.exists():
                record = json.loads(outcome.read_bytes())
                if record.get("exit_status") == "MaintainerStopped":
                    state = "stopped"
        return {**info, "state": state, "request": requested}


def label(text, limit):
    if not text or not text.strip() or len(text) > limit or not text.isprintable():
        raise ValueError(f"Expected printable text, 1 to {limit} characters")
    return text.strip()


@contextmanager
def active_attempt(root):
    attempt = uuid.uuid4().hex
    info = {"attempt": attempt, "trial": root.parents[1].name, "started_at": now()}
    # This inode is also the live owner's lease. A killed process releases it.
    with NamedTemporaryFile(dir=root, mode="w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        json.dump(info, stream)
        stream.flush()
        os.link(stream.name, root / "maintainer.json")
        yield Control(request_path(root, attempt), info)


class Control:
    def __init__(self, path, info):
        self.path = path
        self.info = info

    def check(self):
        if self.path.is_file():
            record = json.loads(self.path.read_bytes())
            if any(record[k] != v for k, v in self.info.items()):
                raise ValueError("Stop identity mismatch")
            raise MaintainerStop({**record, "observed_at": now()})

    @contextmanager
    def watch(self, sock):
        """Wake a blocked completion read, including a stall before HTTP headers."""
        finished = threading.Event()
        interrupted = threading.Event()

        def monitor():
            while not finished.wait(0.1):
                if self.path.is_file():
                    interrupted.set()
                    with suppress(OSError):
                        guard.shutdown(socket.SHUT_RDWR)
                    return

        self.check()
        with sock.dup() as guard:
            thread = threading.Thread(target=monitor, daemon=True)
            thread.start()
            try:
                yield
            except (OSError, ValueError, http.client.HTTPException) as exc:
                if interrupted.is_set() and not isinstance(exc, TimeoutError):
                    self.check()
                raise
            finally:
                finished.set()
                thread.join()


def record_guard(trial, scope, by, reason, cleanup):
    """Explicit retrospective attribution. A global guard cannot identify a trial."""
    config = (trial / "config.json").read_bytes()
    binding = json.loads(config)
    if (
        trial.is_symlink()
        or binding["trial_name"] != trial.name
        or Path(binding["trials_dir"]).resolve() != trial.parent.resolve()
        or (trial / "result.json").exists()
    ):
        raise ValueError(
            "Expected the original interrupted trial without a Harbor result"
        )
    evidence = scope.read_bytes()
    data = json.loads(evidence)
    trigger = data["whole_command_global_guard"]["trigger"]
    if (
        data["passed"] is not False
        or (data.get("failure") or {}).get("type") != "WholeCommandGlobalGuardExceeded"
        or not trigger
        or not trigger.get("reasons")
        or data["cleanup"]["verified"] is not True
    ):
        raise ValueError("Expected a closed, guard-stopped memory scope")
    return publish(
        trial / "host-guard.json",
        {
            "trial": trial.name,
            "config_sha256": hashlib.sha256(config).hexdigest(),
            "scope_result_sha256": hashlib.sha256(evidence).hexdigest(),
            "by": label(by, 80),
            "uid": os.getuid(),
            "recorded_at": now(),
            "reason": label(reason, 512),
            "scope_cleanup_verified": True,
            "container_cleanup_note": label(cleanup, 512),
            "limits": trigger["reasons"],
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path, help="Path to one trials/NAME directory")
    parser.add_argument("--attempt", help="ID from inspection. Omit to inspect only.")
    parser.add_argument("--by", help="Maintainer identity or policy label")
    parser.add_argument("--reason", help="Why stop now? Include an evidence reference.")
    parser.add_argument(
        "--record-guard",
        type=Path,
        metavar="SCOPE_RESULT",
        help="Attribute a prior host interruption to an ungraded trial",
    )
    parser.add_argument(
        "--cleanup", help="Observed container cleanup or outstanding work"
    )
    args = parser.parse_args()
    guard = args.record_guard
    if guard or args.cleanup is not None:
        if (
            not guard
            or args.attempt is not None
            or not all((args.by, args.reason, args.cleanup))
        ):
            parser.error(
                "Guard attribution requires --record-guard, --by, --reason and --cleanup only"
            )
        try:
            print(
                json.dumps(
                    record_guard(args.trial, guard, args.by, args.reason, args.cleanup),
                    indent=2,
                )
            )
        except (OSError, ValueError, KeyError) as exc:
            parser.error(str(exc))
        return
    supplied = [x is not None for x in (args.attempt, args.by, args.reason)]
    if any(supplied) and not all(supplied):
        parser.error("Stopping requires --attempt, --by and --reason together")
    try:
        print(
            json.dumps(
                inspect_attempt(
                    args.trial, attempt=args.attempt, by=args.by, reason=args.reason
                ),
                indent=2,
            )
        )
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
