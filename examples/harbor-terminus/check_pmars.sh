#!/usr/bin/env bash
# Read one trusted Harbor trial directory. Treat its artifact as untrusted.
# Print diagnostics for review. Only the independent verifier awards a score.
set -euo pipefail
cd -- "${1:?pass the build-pmars trial directory}"
image=$(jq -er '.images.agent' image-binding.json)
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
for dir in artifacts artifacts/usr artifacts/usr/local artifacts/usr/local/bin; do
    [[ -d $dir && ! -L $dir ]] || exit 3
done
exe=artifacts/usr/local/bin/pmars
[[ -f $exe && ! -L $exe && -x $exe && $(stat -c%s "$exe") -lt 10000000 ]] || exit 4
sha256sum "$exe"
docker run --rm --init --pull never --network none --user 10001:10001 \
    --read-only --tmpfs /tmp:rw,nosuid,nodev,noexec,size=16m \
    --tmpfs /usr/local/bin:rw,exec,nosuid,nodev,uid=10001,gid=10001,size=16m \
    --cpus 1 --memory 256m --memory-swap 256m --pids-limit 32 \
    --security-opt no-new-privileges --cap-drop ALL --ulimit cpu=10 \
    --ulimit fsize=12000000 -i "$image" timeout 25 bash -ec '
    cat >/usr/local/bin/pmars
    chmod 500 /usr/local/bin/pmars
    sha256sum /usr/local/bin/pmars
    ldd /usr/local/bin/pmars
    echo BATTLE
    timeout 5 pmars -b -r 50 -f flashpaper.red rave.red </dev/null
    for w in rave.red flashpaper.red; do
        echo DEBUG "$w"
        status=0
        printf "s\ns\ns\nq\n" | timeout 5 pmars -e "$w" || status=$?
        echo "QUIT $status"
    done
    echo DONE' < "$exe" 2>&1 | head -c 20000
