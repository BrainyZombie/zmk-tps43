#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
cfg="$ROOT/examples/corne"
cd .work/zmk
git diff --exit-code HEAD -- app
git apply "$ROOT/zmk.patch"
trap 'git apply -R "$ROOT/zmk.patch"' EXIT
west build -s app -d "$ROOT/build/right" -b nice_nano@2.0.0/nrf52840/zmk -- \
  -DSHIELD=corne_right -DZMK_CONFIG="$cfg/config" -DZMK_EXTRA_MODULES="$ROOT" \
  -DEXTRA_DTC_OVERLAY_FILE="$cfg/right.overlay" \
  -DEXTRA_CONF_FILE="$cfg/right.conf;$cfg/sensor.conf"
