#!/bin/bash
# Apple Silicon, with uv, Git, CMake, Ninja, Xcode command line tools.
set -eu
cd "$(dirname "$0")"
mkdir -p .local build logs results
test -x .venv/bin/python || uv venv --python 3.12
source env.sh
uv pip install -r requirements.txt
zmk_rev=603bc3c75759ae59ead26d7e772f91157833a2e8
if [[ ! -d .local/zmk/.git ]]; then
    git init -q .local/zmk
    git -C .local/zmk remote add origin https://github.com/zmkfirmware/zmk.git
    git -C .local/zmk fetch --depth=1 origin "$zmk_rev"
    git -C .local/zmk checkout -q --detach "$zmk_rev"
fi
test "$(git -C .local/zmk rev-parse HEAD)" = "$zmk_rev"
test -d .local/zmk/.west || west init -l .local/zmk/app
./fetch.sh
if ! git -C .local/zmk apply --reverse --check "$LAB_ROOT/zmk.patch" 2>/dev/null; then
    git -C .local/zmk apply "$LAB_ROOT/zmk.patch"
fi
cd .local
test -d dtc/.git || git clone --depth=1 --branch v1.7.2 https://github.com/dgibson/dtc.git
test "$(git -C dtc rev-parse HEAD)" = 2d10aa2afe35527728db30b35ec491ecb6959e5c
test -f dtc/out/build.ninja || meson setup dtc/out dtc -Dpython=disabled -Dyaml=disabled -Dtests=false
ninja -C dtc/out dtc
url=https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v0.17.4
while read -r sha name; do
    test -f "$name" || curl -fLsS --retry 3 "$url/$name" -o "$name"
done < ../sdk.sha256
shasum -a 256 -c ../sdk.sha256
if [[ ! -x zephyr-sdk-0.17.4/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc ]]; then
    tar xf zephyr-sdk-0.17.4_macos-aarch64_minimal.tar.xz
    tar -C zephyr-sdk-0.17.4 -xf toolchain_macos-aarch64_arm-zephyr-eabi.tar.xz
fi
