#!/usr/bin/env bash
# Build locally. Neither the guest nor the compiler is distributed by the Lab.
set -euo pipefail
umask 022
dest=$(realpath "${1:?supply a new build directory}")
kernel=$(realpath "${2:?supply a bootable x86-64 bzImage}")
rev=3237c1496bb7566637d2bacf51c67d8c984d4e56
image=rust@sha256:ee8a3230f0354f37138a93947f3e75893448215e160623e125340aa2da114b1d
mkdir "$dest"
cp "$(dirname "$0")/init.c" "$dest/"
cd "$dest"
curl -fsSL "https://codeload.github.com/anthropics/rattle/tar.gz/$rev" -o source.tgz
echo '4e5d430bc3da0ac290af65d97899923e08cb2941e95258d198666c8b752446f0  source.tgz' | sha256sum -c -
tar xzf source.tgz
mkdir rust guest
container() {
    docker run --rm --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges \
        --memory 24g --pids-limit 512 --cpus 16 --network="$1" \
        -v "$dest/rattle-$rev:/src:ro" -v "$dest/rust:/build" -v "$dest/init.c:/init.c:ro" \
        -w /src/antt -e CARGO_TARGET_DIR=/build/target -e CARGO_HOME=/build/cargo \
        -e HOME=/build -e RUSTUP_HOME=/build/rustup -e RUSTUP_TOOLCHAIN=nightly-2026-08-15 \
        "$image" sh -ec "$2"
}
container bridge 'rustup toolchain install --no-self-update nightly-2026-08-15 --profile minimal
                 cargo fetch --locked'
container none 'cargo build -j16 --locked --offline --release --config profile.release.lto=false --config profile.release.codegen-units=16 -p antt -p antt-core
    cd /build
    mkdir -p root/dev root/proc root/tmp root/work/src
    gcc -static -O2 -Wall /init.c -o root/init
    cp -L --parents /lib64/ld-linux-x86-64.so.2 /lib/x86_64-linux-gnu/libgcc_s.so.1 /lib/x86_64-linux-gnu/libc.so.6 /lib/x86_64-linux-gnu/libm.so.6 root
    cp target/release/antt target/release/antt-core root/'
cp "$kernel" guest/kernel
cd rust/root
printf '{"name":"pilot"}\n' >work/antt-project.json
find init dev proc tmp work lib64 lib antt antt-core -print | cpio -o -H newc --owner=0:0 >../../guest/base.cpio
cd ../../guest
sha256sum kernel base.cpio >SHA256SUMS
