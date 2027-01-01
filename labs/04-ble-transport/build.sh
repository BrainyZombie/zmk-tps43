#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
(
  cd .local/zmk
  if git apply --check "$LAB_ROOT/zmk.patch" 2>/dev/null; then
    git apply "$LAB_ROOT/zmk.patch"
  fi
  git apply --reverse --check "$LAB_ROOT/zmk.patch"
  west build -s app -d "$LAB_ROOT/build/right" -b nice_nano@2.0.0/nrf52840/zmk -- \
    -DZMK_EXTRA_MODULES="$LAB_ROOT/firmware" -DLAB="$LAB_ROOT/firmware" -DKEYMAP_FILE="$LAB_ROOT/firmware/lab.keymap" \
    -DEXTRA_CONF_FILE="$LAB_ROOT/firmware/prj.conf;$LAB_ROOT/firmware/tps43.conf"
)
python verify.py
python tests/arm.py
