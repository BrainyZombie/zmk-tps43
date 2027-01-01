#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
(
  cd .local/zmk
  west build -d "$LAB_ROOT/build/right" -s "$LAB_ROOT/firmware" -b nice_nano@2.0.0/nrf52840 -- \
    -DBOARD_ROOT="$PWD/app/module" -DDTS_ROOT="$PWD/app/module"
)
python verify.py
