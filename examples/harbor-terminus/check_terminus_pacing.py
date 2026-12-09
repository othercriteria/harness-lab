"""Exercise the real Bash/tmux pacing adapter in a prepared offline COBOL image."""

import argparse
import asyncio
import json
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from terminus_pacing import PacedTerminus2


class ControlEnvironment:
    default_user = None

    def __init__(self, name):
        self.session_id = name

    async def exec(self, command, **kwargs):
        process = await asyncio.create_subprocess_exec(
            "docker",
            "exec",
            self.session_id,
            "bash",
            "-c",
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        return SimpleNamespace(
            return_code=process.returncode,
            stdout=stdout.decode(),
            stderr=stderr.decode(),
        )


async def controls(environment, logs):
    agent = object.__new__(PacedTerminus2)
    agent.options = SimpleNamespace(
        record_terminal_session=False, tmux_pane_width=160, tmux_pane_height=40
    )
    agent.logs_dir = logs
    agent._extra_env = {}
    await environment.exec("mkdir -p /logs/agent")
    await agent.setup(environment)
    session = agent._session

    async def send(keys, duration, reason):
        command = SimpleNamespace(keystrokes=keys, duration_sec=duration)
        timed_out, screen = await agent._execute_commands([command], session)
        assert not timed_out
        record = json.loads(
            (logs / "terminal-waits.jsonl").read_text().splitlines()[-1]
        )
        print(json.dumps({"keys": keys, **record}), flush=True)
        assert record["reason"] == reason, record
        if reason == "confirmed_prompt":
            assert record["elapsed_s"] < duration - 0.5, record
        else:
            assert record["elapsed_s"] >= duration - 0.02, record
        return screen

    await send(
        "cd /app && cobc -x -o /tmp/demo src/program.cbl && echo compiled\n",
        4,
        "confirmed_prompt",
    )
    assert (await environment.exec("test -x /tmp/demo")).return_code == 0
    await send(
        "mkfifo /tmp/slow; (sleep 3; echo finished > /tmp/slow) &\n", 0.1, "stock"
    )
    await send("cat /tmp/slow\n", 1, "requested_wait")
    assert "finished" in (await send("", 2.5, "stock")).splitlines()
    await send("cat\n", 1, "requested_wait")
    await environment.exec("echo only-from-file > /tmp/probe")
    screen = await send("cat /tmp/probe\n", 1, "requested_wait")
    assert "only-from-file" not in screen
    await send("C-d", 0.2, "stock")
    assert "only-from-file" in (await send("cat /tmp/probe\n", 1, "stock")).splitlines()
    await send("pwd\n", 3, "confirmed_prompt")
    await send("pwd\n", 1, "stock")
    await send("false\n", 0.1, "stock")
    assert "status=1" in (await send('echo "status=$?"\n', 0.1, "stock")).splitlines()
    await send("set +o history\n", 0.1, "stock")
    await send("head -1 /tmp/probe\n", 1, "requested_wait")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root",
        type=Path,
        help="Bulk root containing a prepared cobol-modernization task",
    )
    args = parser.parse_args()
    image = json.loads(
        (args.root / "build/cobol-modernization/images.json").read_text()
    )["agent"]
    name = "hl-pacing-control-" + uuid4().hex
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "-d",
            "--name",
            name,
            "--network",
            "none",
            "--cpus",
            "1",
            "--memory",
            "256m",
            "--pids-limit",
            "64",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            image,
            "sleep",
            "120",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    try:
        with tempfile.TemporaryDirectory() as directory:
            asyncio.run(controls(ControlEnvironment(name), Path(directory)))
    finally:
        subprocess.run(
            ["docker", "rm", "-f", name], check=True, stdout=subprocess.DEVNULL
        )


if __name__ == "__main__":
    main()
