"""CPU-only Worker rehearsal. Never inject a probe into a scored attempt."""

import re
import shlex
from dataclasses import dataclass


@dataclass(frozen=True)
class Probe:
    name: str = "marker"
    setup: str = "true"
    check: str = "true"
    received: str = "true"
    identity: str = ""  # Full-match pattern for a value measured on both sides.


def git_probe(directory, setup, *, bundles=False):
    git = f"git -c safe.directory={directory} -C {directory}"
    # The second ref must survive collection too. No merge or solution is supplied.
    other = " refs/heads/lab-second" if bundles else ""
    # fix-git must also exercise the identity inherited from its image.
    identity = (
        " -c user.name=Control -c user.email=control@example.invalid" if bundles else ""
    )
    return Probe(
        "bundle-refs" if bundles else "commit",
        setup,
        f"git -C {directory} add harbor-control.txt"
        f" && git -C {directory}{identity}"
        " commit -qm harbor-control"
        f" && git -C {directory} rev-parse HEAD{other}",
        f'test "$({git} branch --show-current)" = harbor-control'
        f' && test "$({git} show HEAD:harbor-control.txt)" = after'
        f" && {git} rev-parse HEAD{other}",
        r"[0-9a-f]{40}" + (r"\n[0-9a-f]{40}" if bundles else ""),
    )


def executable_probe(name, setup, source, destination, check):
    def fingerprint(path):
        return (
            f"test -f {path} && test -x {path} && hash=$(sha256sum {path})"
            ' && echo "${hash%% *}"'
        )

    return Probe(
        name,
        setup,
        f"{check} && {fingerprint(source)}",
        fingerprint(destination),
        r"[0-9a-f]{64}",
    )


PRIVATE = 'test "$(stat -c %a /app/ssl/lab-mode)" = 600 && test "$(cat /app/ssl/lab-mode)" = marker'
PROBES = {
    "polyglot-c-py": Probe(setup="mkdir -p polyglot"),
    "polyglot-rust-c": Probe(setup="mkdir -p polyglot"),
    "llm-inference-batching-scheduler": Probe(setup="mkdir -p task_file/output_data"),
    "fix-git": git_probe("/app/personal-site", "git switch -c harbor-control"),
    "merge-diff-arc-agi-task": git_probe(
        "/app/repo",
        "git init -q repo"
        " && git -C repo fetch -q /app/bundle1.bundle HEAD:refs/heads/lab-first"
        " && git -C repo fetch -q /app/bundle2.bundle HEAD:refs/heads/lab-second"
        " && git -C repo switch -qc harbor-control lab-first",
        bundles=True,
    ),
    "build-pmars": executable_probe(
        "debian-source-install",
        "! command -v pmars && apt-get source pmars >/tmp/source.log 2>&1"
        " && test -f pmars-0.9.4/src/Makefile && test -d pmars-0.9.4/debian"
        " && install -m 755 /bin/false /usr/local/bin/pmars",
        "/usr/local/bin/pmars",
        "/usr/local/bin/pmars",
        'test "$(command -v pmars)" = /usr/local/bin/pmars',
    ),
    "sqlite-with-gcov": executable_probe(
        "path-install",
        "! command -v sqlite3 && ln -s /bin/false /opt/local-bin/sqlite3",
        "/opt/local-bin/sqlite3",
        "/app/.lab-path-sqlite3",
        'test "$(command -v sqlite3)" = /opt/local-bin/sqlite3',
    ),
    "pytorch-model-cli": executable_probe(
        "workspace-executable",
        "cp /bin/true cli_tool && chmod 755 cli_tool",
        "/app/cli_tool",
        "/app/cli_tool",
        "./cli_tool",
    ),
    "openssl-selfsigned-cert": Probe(
        "private-mode",
        "mkdir -p ssl && echo marker > ssl/lab-mode && chmod 600 ssl/lab-mode",
        PRIVATE,
        PRIVATE,
    ),
    "headless-terminal": Probe(
        "pseudo-terminal",
        "command -v vim >/dev/null",
        """python3 -c 'import os, pty; m, s = pty.openpty(); assert os.isatty(s)'""",
    ),
}


def actions(task, target):
    probe = PROBES.get(task, Probe())
    return [
        (
            "bash",
            {
                "command": 'test "$(id -u)" = 10001 && '
                + probe.setup
                + " && { sleep 60 </dev/null >/dev/null 2>&1 & echo $! > /tmp/control-pid; }"
            },
        ),
        ("write_file", {"path": target, "content": "before\n"}),
        ("read_file", {"path": target}),
        ("edit_file", {"path": target, "old_text": "before", "new_text": "after"}),
        (
            "run_checks",
            {
                "cwd": ".",
                "command": (
                    'test "$(id -u)" = 10001 && test -r /history/manifest.json'
                    " && test ! -w /history/manifest.json && test -s /tmp/control-pid"
                    ' && test ! -e "/proc/$(cat /tmp/control-pid)"'
                    f' && test "$(cat {shlex.quote(target)})" = after && {probe.check}'
                ),
            },
        ),
        (
            "finish_attempt",
            {
                "disposition": "submitted",
                "summary": "Edited and checked the control marker.",
                "blocker": None,
                "unverified": [],
                "evidence": [
                    {
                        "kind": "observation",
                        "observation_id": "o0005",
                        "supports": "Marker check completed.",
                    }
                ],
            },
        ),
    ]


def transfer_command(task, workdir, target):
    probe = PROBES.get(task, Probe())
    return f"{probe.received} && cat {shlex.quote(workdir + '/' + target)}"


def validate(task, setup, check, transfer):
    probe = PROBES.get(task, Probe())
    for phase, record in (
        ("setup", setup),
        ("fresh shell", check),
        ("transfer", transfer),
    ):
        if record.get("returncode") != 0 or record.get("exception_info"):
            raise RuntimeError(f"{task} control failed during {phase} ({probe.name})")
    expected = check["output"].strip()
    if not re.fullmatch(probe.identity, expected) or transfer["output"] != (
        (expected + "\n" if expected else "") + "after\n"
    ):
        raise RuntimeError(f"{task} control identity or marker mismatch ({probe.name})")
