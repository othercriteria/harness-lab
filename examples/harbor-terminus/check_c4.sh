#!/usr/bin/env bash
# Independent diagnostic on the public sample. Pass a trusted Harbor trial.
set -euo pipefail
cd -- "${1:?pass the reshard-c4-data trial directory}"
image=$(jq -er '.images.agent' image-binding.json)
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
for dir in artifacts artifacts/app; do
    [[ -d $dir && ! -L $dir ]] || exit 3
done
cd artifacts/app
files=(compress.py decompress.py pyproject.toml)
if [[ -e uv.lock ]]; then files+=(uv.lock); fi
for f in "${files[@]}"; do
    [[ -f $f && ! -L $f && $(stat -c%s "$f") -lt 1000000 ]] || exit 4
done
tar -cf - "${files[@]}" | docker run --rm --init --pull never --network none \
    --user 10001:10001 --read-only --tmpfs /tmp:rw,nosuid,nodev,size=3g \
    --cpus 1 --memory 4g --memory-swap 4g --pids-limit 64 \
    --security-opt no-new-privileges --cap-drop ALL --ulimit cpu=180 \
    -e HOME=/tmp -e UV_OFFLINE=1 -i "$image" timeout 300 bash -ec '
    cd /tmp
    tar -xf - --no-same-owner --no-same-permissions
    uv sync
    uv run compress.py /app/c4_sample /tmp/packed
    python -IS -c "
import os
count = maximum = fanout = 0
for root, dirs, files in os.walk(\"packed\"):
    fanout = max(fanout, len(files) + len(dirs))
    for name in files:
        count += 1
        maximum = max(maximum, os.path.getsize(os.path.join(root, name)))
print(count, \"files, max bytes\", maximum, \"max entries\", fanout)
assert count and maximum <= 15 * 1024**2 and fanout <= 30
"
    uv run decompress.py /tmp/packed
    diff -qr --no-dereference /app/c4_sample /tmp/packed
    echo "Exact public sample round trip."' 2>&1 | tail -c 2000
