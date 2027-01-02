"""Container-only Worker filesystem and command operations. Invoked by the outer runner."""

import ctypes
import json
import os
import resource
import select
import signal
import sys
import time
from pathlib import Path

TOOL_DIR = "/opt/harness-worker"
UID = 10001
sys.path.insert(0, TOOL_DIR)


def quiesce(process):
    # As a child subreaper we adopt orphaned descendants, including background jobs
    # that created their own process groups. Only signal our own children.
    end = time.monotonic() + 3
    children = Path(f"/proc/self/task/{os.getpid()}/children")
    reaped = 0
    while time.monotonic() < end:
        process.poll()  # Preserve the direct shell's exit status.
        for pid in map(int, children.read_text().split()):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if process.poll() is not None:
            try:
                pid, _ = os.waitpid(-1, os.WNOHANG)
                reaped += int(pid > 0)
            except ChildProcessError:
                return {"verified": True, "reaped_descendants": reaped}
        time.sleep(0.01)
    raise RuntimeError("Worker processes did not quiesce")


def starter_command(command, timeout, runner):
    """Run in the same cgroup, with a separate uid, file tree and no procfs."""
    preview_sent = False

    def monitor(streams):
        nonlocal preview_sent
        if select.select([sys.stdin], [], [], 0)[0]:
            # The controller cancels by closing its pipe. No model input here.
            return "cancelled"
        if not preview_sent and any(streams.values()):
            preview = {k: v[:512].decode(errors="replace") for k, v in streams.items()}
            print(json.dumps({"preview": preview}), flush=True)
            preview_sent = True

    argv = [
        "setpriv",
        "--no-new-privs",
        "chroot",
        "--userspec=10002:10002",
        "--groups=10002",
        "/opt/starter-root",
        "/bin/bash",
        "--noprofile",
        "--norc",
        "-c",
        'cd /app && exec /bin/bash --noprofile --norc -c "$1"',
        "starter",
        command,
    ]
    result = runner(argv, timeout, cleanup=quiesce, monitor=monitor)
    # Only the trusted supervisor can publish the bounded text to the live tree.
    with open("/.starter.pending", "x", encoding="utf-8") as stream:
        stream.write(result["stdout"])
    os.rename("/.starter.pending", "/starter.stdout")
    return result


def bounded_decode(data):
    # The decoder runs after dropping privileges. Contain native failures and
    # bound its output before forwarding anything through docker exec.
    import site
    import tempfile

    from harness_lab.tools.png_decoder import decode_png

    # -IS excludes the workspace, user site, site hooks and .pth execution.
    sys.path.extend(site.getsitepackages())

    if ctypes.CDLL(None).prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise RuntimeError("Cannot restrict image decoder")
    cap = 2560 * 1024  # 768 x 768 RGB in base64, plus JSON
    with tempfile.TemporaryFile(dir="/tmp") as spool:
        pid = os.fork()
        if pid == 0:
            try:
                os.dup2(spool.fileno(), 1)
                os.dup2(os.open(os.devnull, os.O_WRONLY), 2)
                resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
                resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
                resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
                resource.setrlimit(resource.RLIMIT_FSIZE, (cap, cap))
                signal.alarm(5)
                result = json.dumps(decode_png(data)).encode()
                spool.write(result)
                spool.flush()
                os._exit(0)
            finally:
                os._exit(1)
        _, status = os.waitpid(pid, 0)
        if status == 0:
            spool.seek(0)
            return json.loads(spool.read(cap))
    return {
        "error": "Unable to decode within limits. Use a single-frame PNG of at most 8 megapixels."
    }


def preview_bash(result, directory="/tmp"):
    """Keep the captured text in task scratch, never a controller-side path."""
    if result["stopped_by"]:
        return result
    text = result["stdout"] + result["stderr"]
    data = text.encode()
    if len(data) <= 8192 and text.count("\n") + int(not text.endswith("\n")) <= 2000:
        return result

    # Called only after the shell is quiescent and privileges have been dropped.
    # An exclusive create avoids following existing task-controlled names.
    path = Path(directory) / ("pi-output-" + os.urandom(8).hex() + ".txt")
    try:
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as stream:
            stream.write(data)
    except OSError:
        path = None
    recovery = (
        f"Saved in task: {path} (use grep, sed or cut)."
        if path
        else "Could not save capture."
    )
    marker = f"\n[Middle omitted from {len(data)} bytes. {recovery}]\n"
    # Stay below both native pi limits, even on thousands of empty lines.
    head = data[:2048].decode(errors="ignore")
    tail = data[-(8192 - 2048 - len(marker.encode())) :].decode(errors="ignore")
    head = "\n".join(head.split("\n")[:500])
    tail = "\n".join(tail.split("\n")[-1498:])
    return dict(
        result, preview=head + marker + tail, capture_path=str(path) if path else None
    )


def main():
    import sandbox_worker

    import harness_lab.tools.read_file as read_file
    import harness_lab.tools.run_checks as run_checks

    request = json.loads(sys.stdin.buffer.readline())
    mode = request["mode"]
    args = request["args"]
    if mode in ("execute", "starter"):
        # Only the outer supervisor retains its UID. The model shell and descendants
        # have no privilege transitions, a process limit, and a per-file size limit.
        if (
            Path(__file__).resolve().parent != Path(TOOL_DIR)
            or not Path("/.dockerenv").exists()
        ):
            raise RuntimeError(
                "This helper runs only in the prepared disposable container"
            )
        PR_SET_CHILD_SUBREAPER = 36
        if ctypes.CDLL(None).prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
            raise RuntimeError("Cannot supervise task descendants")
        # RLIMIT_NPROC includes unrelated threads with the same real UID.
        # Only omit it when setup verified the aggregate Docker cgroup cap.
        if not (Path(TOOL_DIR) / "bounded-pids").is_file():
            resource.setrlimit(resource.RLIMIT_NPROC, (128, 128))
        file_bytes = sandbox_worker.HARBOR_COMMAND_FILE_MIB << 20
        resource.setrlimit(resource.RLIMIT_FSIZE, (file_bytes, file_bytes))
        if mode == "starter":
            return starter_command(
                args["command"], request["timeout"], sandbox_worker.run_command
            )
        argv = [
            "setpriv",
            "--reuid",
            str(UID),
            "--regid",
            str(UID),
            "--clear-groups",
            "--no-new-privs",
            "bash",
            "--noprofile",
            "--norc",
            "-c",
            args["command"],
        ]
        result = sandbox_worker.run_command(argv, request["timeout"], cleanup=quiesce)
        if request.get("bash_preview") is not True:
            return result
    # Workspace operations use the same permissions as the shell.
    os.setgroups([])
    os.setgid(UID)
    os.setuid(UID)
    if mode == "execute":
        return preview_bash(result)
    root = Path.cwd()
    if mode == "view_image":
        path = read_file.validate(args)["path"]
        try:
            data = read_file.read_bytes(root, path)
        except (OSError, ValueError):
            return {"error": "Expected a readable workspace file of at most 16 MiB."}
        return bounded_decode(data)
    if mode == "snapshot":
        return run_checks.recovery_snapshot(root, args["outputs"])
    if mode == "identity":
        return run_checks.identity(root, args["cwd"])
    if mode == "read_file":
        return read_file.read(root, args)
    if mode not in {"edit_file", "write_file"}:
        raise ValueError("Unsupported operation")
    if args["path"].startswith("/workspace/"):
        args["path"] = args["path"].removeprefix("/workspace/")
    sandbox_worker.WORKSPACE = root
    try:
        outcome = getattr(sandbox_worker, mode)(args, persistent_scratch=True)
        return {"returncode": 0, "stdout": json.dumps(outcome), "stderr": ""}
    except sandbox_worker.EditError as error:
        return {"returncode": 1, "stderr": json.dumps(error.details), "stdout": ""}


if __name__ == "__main__":
    print(json.dumps(main()))
