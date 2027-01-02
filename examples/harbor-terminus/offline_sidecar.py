"""Generate a startup-only variant of Harbor 0.30.0's pinned offline sidecar."""

import hashlib
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory

# Every upstream input is reviewed as a unit. Never modify the installed client.
PINS = {
    "Dockerfile": "a2385dd6b3eee6e04c49b467df84ed2a273fd402a9cdd404a64fb535e9b26ff7",
    "allowlist.txt": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "bin/network-policy": "ff1cacfb95e17cda3668f389176ae54e5e4139cff12ee54b4d745722ad0ff0b2",
    "entrypoint.sh": "2e225ed745eb5976f93afd52d91c844b954b5f6f45373fb70c4c509e36d1e069",
    "gost.yaml": "78c18e58efbc7c8e226cb311e2a4cf3863d5a2f3e54b3bf15a0ea4b885345290",
}
COMPOSE = "6a7e63d3cdad6d7be919d110e536b8dbc52b871d0ee3a5195d65cbd0e5e36ca6"

# The pinned entrypoint empties the file *before* spawning GOST. There is no
# previously loaded nonempty list to expire. Require the unchanged packet
# filter and a listening proxy before letting Harbor publish its ready file.
# Port 12345 is 3039 in /proc/net/tcp{,6}. State 0A means LISTEN.
BOOT = r"""
[ "$INITIAL_NETWORK_MODE" = no-network ] || exit 2
[ -z "$INITIAL_ALLOWED_HOSTS" ] || exit 2
[ -f "$ALLOWLIST" ] && [ ! -s "$ALLOWLIST" ] || exit 2
/opt/egress-sidecar/install-initial-policy
tries=0
until awk '$2 ~ /:3039$/ && $4 == "0A" {found=1} END {exit !found}' /proc/net/tcp*; do
  kill -0 "$gost_pid"
  tries=$((tries+1))
  [ "$tries" -lt 100 ] || exit 1
  sleep 0.05
done
kill -0 "$gost_pid"
"""


def pinned(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unreviewed Harbor sidecar input: {path.name}")
    return data.decode()


def render(source, compose, output):
    files = {name: pinned(source / name, digest) for name, digest in PINS.items()}
    health = pinned(compose, COMPOSE)
    # Copy only the upstream function definitions and invoke its exact rule
    # installer. Leave the live network-policy command (including waits) intact.
    functions = files["bin/network-policy"].split("\nensure_file\n")[0]
    files["install-initial-policy"] = functions + "\nsetup_nftables\nnftables_enabled\n"
    files["Dockerfile"] += (
        "\nCOPY --chmod=755 install-initial-policy /opt/egress-sidecar/\n"
    )
    start, rest = files["entrypoint.sh"].split('case "$INITIAL_NETWORK_MODE" in')
    _, ready = rest.split("\nesac\n")
    files["entrypoint.sh"] = start + BOOT + ready
    context = output / "sidecar"
    for name, body in files.items():
        path = context / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        path.chmod(0o644)
    overlay = output / "offline.yaml"
    overlay.write_text(
        health.replace(
            "      interval: 1s",
            "      start_period: 1s\n      start_interval: 250ms\n      interval: 1s",
        )
    )
    return context, overlay


@cache
def generated(source, compose):
    # Keep the overlay alive through Compose down, even after a failed start.
    directory = TemporaryDirectory(prefix="lab-offline-")
    context, overlay = render(source, compose, Path(directory.name))
    return context, overlay, directory
