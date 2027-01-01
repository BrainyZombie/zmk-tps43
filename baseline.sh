#!/bin/bash
# Compile-only reference. No experimental hardware, no deployable artifacts.
set -eu
cd "$(dirname "$0")"
source env.sh
cd .work/zmk
git diff --exit-code HEAD -- app
for side in right left; do
    out="$ROOT/build/stock-$side"
    west build -p always -s app -d "$out" -b nice_nano@2.0.0/nrf52840/zmk -- \
        -DSHIELD="corne_$side" -DZMK_CONFIG="$ROOT/examples/corne/config"
    grep -F 'boards/shields/corne/corne.keymap' "$out/CMakeCache.txt"
    grep -E '^CONFIG_(BOARD_TARGET|SHIELD|ZMK_SPLIT|ZMK_SPLIT_ROLE_CENTRAL)=' "$out/zephyr/.config"
    shasum -a 256 "$out/zephyr/zmk.elf"
    rm -f "$out/zephyr/"zmk.{bin,hex,uf2,elf}
done
