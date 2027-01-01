#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
out=$(python -c 'from image_config import BUILD; print(BUILD)')
autoconf="$(python -c 'from image_config import Z; print(Z)')/include/generated/zephyr/autoconf.h"
python verify.py
python tests/arm.py
python tests/usb_host.py
python -m unittest discover -s tests -p test_control.py
python -m unittest discover -s tests -p test_profiles.py
if [[ ${TPS43_IMAGE:-6BR} == 6BL ]]; then exit 0; fi
python tests/link.py
python -m unittest discover -s tests -p test_pressure.py
python tests/studio.py  # also exercises the stock chords
python tests/saved_keymap.py
python tests/sensor.py
flags=(-std=c11 -O1 -g -fsanitize=address,undefined -Wall -Wextra -Werror -Isrc -Isrc/sensor)
clang "${flags[@]}" tests/track.c src/sensor/track.c -o "$out"/test-track
"$out"/test-track
clang "${flags[@]}" -include "$autoconf" \
    tests/live.c src/apple/{encoder,features}.c -o "$out"/test-live
"$out"/test-live
clang "${flags[@]}" -include "$autoconf" \
    tests/geometry.c src/apple/encoder.c -o "$out"/test-region
"$out"/test-region
clang "${flags[@]}" -DCONFIG_TPS43_APPLE_WIDTH_MM=150 -DCONFIG_TPS43_APPLE_HEIGHT_MM=90 \
    tests/geometry.c src/apple/encoder.c -o "$out"/test-full
"$out"/test-full
python probe/test_windows.py
python probe/test_compare.py
