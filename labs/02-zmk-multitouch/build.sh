#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
case "${1:-}" in
  pad) keymap=lab ;;
  combo) keymap=combo ;;
  *) echo 'Usage: ./build.sh pad|combo' >&2; exit 2 ;;
esac
cd .local/zmk
west build -s app -d "$LAB_ROOT/build/$1" -b nice_nano@2.0.0/nrf52840/zmk -- \
    -DLAB="$LAB_ROOT/firmware" -DLAB_STAGE="$1" \
    -DKEYMAP_FILE="$LAB_ROOT/firmware/$keymap.keymap" \
    "-DEXTRA_CONF_FILE=$LAB_ROOT/firmware/lab.conf;$LAB_ROOT/firmware/$1.conf"
python "$LAB_ROOT/verify.py" "$1"
