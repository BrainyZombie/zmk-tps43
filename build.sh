#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
cfg="$ROOT/examples/corne"
image=${TPS43_IMAGE:-6A9}
conf="$cfg/right.conf;$cfg/sensor.conf"
case "$image" in
  6A9) ;;
  6A6) conf="$conf;$cfg/6a6.conf" ;;
  *) echo "Only 6A9 and 6A6 can be built. Preserve build/right for 5A5." >&2; exit 1 ;;
esac
while read -r name rev path url; do
  dir=".work/zmk/$path"
  test "$(git -C "$dir" rev-parse HEAD)" = "$rev"
  git -C "$dir" diff --exit-code HEAD -- .
done < sources.lock
cd .work/zmk
git diff --exit-code HEAD -- app
git apply "$ROOT/zmk.patch"
trap 'git apply -R "$ROOT/zmk.patch"' EXIT
west build -s app -d "$ROOT/build/right-$image" -b nice_nano@2.0.0/nrf52840/zmk -- \
  -DSHIELD=corne_right -DZMK_CONFIG="$cfg/config" -DZMK_EXTRA_MODULES="$ROOT" \
  -DEXTRA_DTC_OVERLAY_FILE="$cfg/right.overlay" \
  -DEXTRA_CONF_FILE="$conf"
