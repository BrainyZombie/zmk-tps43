#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
variant=$(python -c 'from image_config import VARIANT; print(VARIANT)')
cfg="$ROOT/examples/corne"
image=${TPS43_IMAGE:-6BR}
case "$image" in
  6BR) side=right; conf="$cfg/sensor.conf" ;;
  6BL) side=left; conf="" ;;
  *) echo "Build 6BR or 6BL only. Preserve rollback images." >&2; exit 1 ;;
esac
conf="${conf:+$conf;}$cfg/6b.conf;$cfg/6b-$side.conf"
if [[ $variant == press1 ]]; then conf="$conf;$cfg/pressure.conf"; fi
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
west build -s app -d "$ROOT/build/$variant/$image" -b nice_nano@2.0.0/nrf52840/zmk -- \
  -DSHIELD=corne_$side -DKEYMAP_FILE="$cfg/macos.keymap" -DZMK_CONFIG="$cfg/config" -DZMK_EXTRA_MODULES="$ROOT" \
  -DEXTRA_DTC_OVERLAY_FILE="$cfg/6b-$side.overlay" \
  -DEXTRA_CONF_FILE="$conf"
