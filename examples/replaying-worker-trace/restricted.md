# Replay a Worker decision under your own restrictions

You can reproduce the recorded rejection of a Worker patch before giving Harness Lab access to your machine. The prepared evaluator passed. A separate Maintainer probe found a defect in the same submitted file. The replay reads those records and prints the decision. The shell below belongs to the operator. Read the mount list and network options before running it.

Use Bash on Linux with unprivileged user namespaces, Git, tar, coreutils, GNU timeout, a trusted Bubblewrap with `--disable-userns`, and a Nix-installed CPython 3.13. Start in a directory you control **outside the Lab checkout**, with those tools already provisioned. If the host disallows user namespaces, use a disposable Linux VM that permits them. A local Nix store lets you mount just Python’s runtime dependencies. The online acquisition below uses Git. Resolving the installed Python closure uses the operator's Nix tooling. Neither capability is passed to the replay.

## Acquire the source and inspect the boundary

Run the blocks in the same Bash shell. The example pins the public revision used for this rehearsal. You can inspect its [replay source](https://github.com/othercriteria/harness-lab/blob/7da6f6b17a2e3f2dd3492f651df54637f7ab48b4/examples/replaying-worker-trace/replay.py) before running anything from it.

```bash
set -euo pipefail
umask 077
audit=$(mktemp -d)
revision=7da6f6b17a2e3f2dd3492f651df54637f7ab48b4
git init -q --bare "$audit/git"
git -C "$audit/git" fetch -q --depth=1 https://github.com/othercriteria/harness-lab.git "$revision"
test "$(git -C "$audit/git" rev-parse FETCH_HEAD)" = "$revision"
mkdir "$audit/source"
git -C "$audit/git" archive "$revision" | tar -x -C "$audit/source"

runtime=$(python3 -I -S -c 'import sys; assert sys.version_info[:2] == (3, 13); print(sys.base_prefix)')
[[ "$runtime" == /nix/store/* ]]
py="$runtime/bin/python3"
nix-store --query --requisites "$runtime" > "$audit/python-closure.txt"
boundary=(bwrap --unshare-all --unshare-user --disable-userns --cap-drop ALL
          --clearenv --new-session --die-with-parent)
while IFS= read -r path; do boundary+=(--ro-bind "$path" "$path"); done < "$audit/python-closure.txt"
locked=("${boundary[@]}" --ro-bind "$audit/source" /lab --remount-ro /)
printf '%s\n' "$revision" > "$audit/revision.txt"
printf '%q ' "${locked[@]}" > "$audit/boundary.txt"
```

The sandbox sees the public source snapshot at `/lab` and the listed Python closure. The root and both sets of mounts are read-only. The mount list omits your home, Git metadata, devices, host sockets, the model store and the Nix daemon socket. The replay needs no writable scratch inside the sandbox. Standard input is closed to user input. The operator retains stdout and stderr outside the sandbox.

## Run the replay

```bash
( ulimit -f 2048    # 2 MiB per output file in Bash
  ulimit -v 524288  # 512 MiB of virtual memory per process
  timeout -k 2s 20s "${locked[@]}" -- "$py" -IBS /lab/examples/replaying-worker-trace/replay.py
) </dev/null > "$audit/replay.txt" 2> "$audit/replay.err"
grep -Fx 'Maintainer decision: rejected' "$audit/replay.txt"
printf 'Operator records: %s\n' "$audit"
```

A successful run exits zero and prints the matching verdict line. The expected decision is also recorded in the [pinned review](https://github.com/othercriteria/harness-lab/blob/7da6f6b17a2e3f2dd3492f651df54637f7ab48b4/examples/replaying-worker-trace/packet/review.json). Inspect `replay.txt` as untrusted text. It includes historical commands and their recorded output. The operator’s evidence directory also holds the exact revision, Python closure and Bubblewrap arguments.

## Check that the restrictions are active

Use operator-written probes for both the allowed and denied cases. No Lab Python runs with relaxed permissions.

**File access.** Try to create the same harmless marker in the exported checkout. In the replay configuration the probe must receive a read-only filesystem error and the host must see no marker. Then allow writes for the probe alone and check the bytes from the host.

```bash
file_probe='import errno, sys
try:
    with open("/lab/.operator-write-control", "xb") as stream:
        stream.write(b"control\n")
    actual = "writable"
except OSError as exc:
    if exc.errno != errno.EROFS: raise
    actual = "read-only"
print(actual)
sys.exit(actual != sys.argv[1])'
marker="$audit/source/.operator-write-control"
"${locked[@]}" -- "$py" -IBS -c "$file_probe" read-only </dev/null > "$audit/file-control.txt"
test ! -e "$marker"
"${boundary[@]}" --bind "$audit/source" /lab --remount-ro / -- \
  "$py" -IBS -c "$file_probe" writable </dev/null >> "$audit/file-control.txt"
grep -Fx control "$marker" >> "$audit/file-control.txt"
rm -- "$marker"
cat "$audit/file-control.txt"
```

**Network access.** Open a temporary listener on the operator’s loopback interface. Only the operator’s connection probe shares the host network for the positive control. Repeat the same connection in the replay namespace. The host checks that it received the positive connection and that no second connection arrived.

```bash
"$py" -IBS - "${locked[@]}" > "$audit/network-control.txt" <<'PY'
import select, socket, subprocess, sys

boundary = sys.argv[1:]
probe = """import errno, socket, sys
try:
    with socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=2):
        pass
except OSError as exc:
    if exc.errno not in (errno.ECONNREFUSED, errno.ENETUNREACH): raise
    sys.exit(10)
"""
with socket.socket() as listener:
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    listener.settimeout(3)
    args = ["--", sys.executable, "-IBS", "-c", probe, str(listener.getsockname()[1])]
    subprocess.run([*boundary, "--share-net", *args], check=True, timeout=5)
    peer, _ = listener.accept()
    peer.close()
    print("shared network: host accepted the control connection", flush=True)
    result = subprocess.run([*boundary, *args], timeout=5)
    if result.returncode != 10 or select.select([listener], [], [], 0)[0]:
        sys.exit("unexpected connection outcome in the private namespace")
    print("private network: connection denied and none received")
PY
cat "$audit/network-control.txt"
```

These checks exercise this revision, interpreter and invocation. You still trust the host kernel, Bubblewrap, the operator’s tools and the mounted Python closure. The Git pin identifies the bytes you chose. The replay checks consistency among records supplied by the project. A live Worker job adds the inference backend, writable job storage, sandbox execution and GPU lifecycle controls. Those require their own checks. [Execution boundaries](../../docs/isolation.md) · [Command permissions inventory (#227)](https://github.com/othercriteria/harness-lab/issues/227)
