#!/bin/bash
set -eu
cd "$(dirname "$0")"
test -x .work/venv/bin/python || uv venv --python 3.12 .work/venv
source env.sh
uv pip install -r requirements.txt
./fetch.sh
test -d .work/zmk/.west || west init -l .work/zmk/app
cd .work
test -d dtc/.git || git clone --depth=1 --branch v1.7.2 https://github.com/dgibson/dtc.git
test "$(git -C dtc rev-parse HEAD)" = 2d10aa2afe35527728db30b35ec491ecb6959e5c
test -f dtc/out/build.ninja || meson setup dtc/out dtc -Dpython=disabled -Dyaml=disabled -Dtests=false
ninja -C dtc/out dtc
url=https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v0.17.0
while read -r sha name; do
    test -f "$name" || curl -fsSL --retry 3 "$url/$name" -o "$name"
done < ../sdk.sha256
shasum -a 256 -c ../sdk.sha256
if [[ ! -x zephyr-sdk-0.17.0/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc ]]; then
    tar xf zephyr-sdk-0.17.0_macos-aarch64_minimal.tar.xz
    tar -C zephyr-sdk-0.17.0 -xf toolchain_macos-aarch64_arm-zephyr-eabi.tar.xz
fi
