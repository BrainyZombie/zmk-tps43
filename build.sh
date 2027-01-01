#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
options=$(python image_config.py)
{
  read -r output
  read -r shield
  read -r conf
  read -r overlays
} <<< "$options"
cfg="$ROOT/examples/corne"
while read -r name rev path url; do
  dir=".work/zmk/$path"
  test "$(git -C "$dir" rev-parse HEAD)" = "$rev"
  git -C "$dir" diff --exit-code HEAD -- .
done < sources.lock
cd .work/zmk
git diff --exit-code HEAD -- app
git apply "$ROOT/zmk.patch"
trap 'git apply -R "$ROOT/zmk.patch"' EXIT
git -C zephyr apply "$ROOT/zephyr.patch"
trap 'git -C zephyr apply -R "$ROOT/zephyr.patch"; git apply -R "$ROOT/zmk.patch"' EXIT
west build -s app -d "$output" -b nice_nano@2.0.0/nrf52840/zmk -- \
  -DSHIELD="$shield" -DKEYMAP_FILE="$cfg/macos.keymap" -DZMK_CONFIG="$cfg/config" -DZMK_EXTRA_MODULES="$ROOT" \
  -DEXTRA_DTC_OVERLAY_FILE="$overlays" \
  -DEXTRA_CONF_FILE="$conf"
