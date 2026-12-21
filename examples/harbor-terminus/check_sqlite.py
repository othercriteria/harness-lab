"""Container-side fresh gcov check. The audit launcher supplies this via stdin."""

import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path


def execute(args, env):
    # Leave no inherited stdin and bound even a noisy executable's output.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.run(
            args,
            cwd="/tmp",
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            timeout=12,
        )
        out.seek(0)
        err.seek(0)
        return proc.returncode, out.read(65536), err.read(4096)


def check(root, notes_root):
    root.mkdir()
    env = {"LC_ALL": "C", "HOME": "/tmp", "PATH": "/usr/bin:/bin"}
    query = "CREATE TABLE t(x); INSERT INTO t VALUES(7),(14); SELECT sum(x),sqlite_version() FROM t;"
    try:
        code, out, err = execute(
            ["/input/sqlite3", ":memory:", query], dict(env, GCOV_PREFIX=str(root))
        )
    except FileNotFoundError:
        return {"status": "unsupported", "reason": "missing executable or interpreter"}
    except OSError:
        return {"status": "unsupported", "reason": "cannot load executable"}
    result = {"query_exit": code, "query_ok": out.strip() == b"21|3.50.4"}
    if code in (126, 127) or b"error while loading shared libraries" in err:
        return dict(
            result, status="unsupported", reason="missing runtime or dependency"
        )
    if code or not result["query_ok"]:
        return dict(result, status="fail", reason="query failed")
    if b"profiling error" in err:
        return dict(result, status="unsupported", reason="counter write error")

    # Preserve the relative object path. GCC may name the very same engine
    # sqlite3.gcno or sqlite3-sqlite3.gcno depending on how it was compiled.
    files = []
    coverage = {"sqlite3.c": None, "shell.c": None}
    result.update(counters=files, lines_percent=coverage)
    for counter in sorted(root.rglob("*.gcda")):
        if not counter.is_relative_to(root / "app/sqlite") or not stat.S_ISREG(
            counter.lstat().st_mode
        ):
            return dict(
                result, status="unsupported", reason="unexpected counter layout"
            )
        rel = counter.relative_to(root / "app/sqlite")
        notes = notes_root / rel.with_suffix(".gcno")
        files.append(str(rel))
        if not notes.is_file():
            return dict(result, status="unsupported", reason="no corresponding note")
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "unit.gcno"
            dest.write_bytes(notes.read_bytes())
            dest.with_suffix(".gcda").write_bytes(counter.read_bytes())
            code, report, errors = execute(["gcov", "-n", str(dest)], env)
        if code or errors:
            return dict(result, status="fail", reason="gcov rejected counter or notes")
        for name, percent in re.findall(
            rb"File '([^'\n]+)'\nLines executed:([0-9.]+)%", report
        ):
            source = os.fsdecode(name).split("/")[-1]
            if source in coverage:
                coverage[source] = max(coverage[source] or 0, float(percent))
    if not files:
        return dict(result, status="fail", reason="no fresh counters")
    if all(v is None for v in coverage.values()):
        return dict(result, status="unsupported", reason="unrecognized source layout")
    if not coverage["sqlite3.c"]:
        return dict(result, status="fail", reason="no engine execution")
    return dict(result, status="pass")


if __name__ == "__main__":
    print(json.dumps(check(Path("/tmp/fresh"), Path("/input/notes"))))
