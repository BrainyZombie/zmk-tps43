#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
variant=$(python -c 'from image_config import VARIANT; print(VARIANT)')
autoconf="$(python -c 'from image_config import Z; print(Z)')/include/generated/zephyr/autoconf.h"
python verify.py
python tests/arm.py
python -m unittest discover -s tests -p test_control.py
if [[ ${TPS43_IMAGE:-6BR} == 6BL ]]; then exit 0; fi
python tests/usb_host.py
python tests/link.py
python -m unittest discover -s tests -p test_pressure.py
python tests/studio.py  # also exercises the stock chords
python tests/sensor.py
flags=(-std=c11 -O1 -g -fsanitize=address,undefined -Wall -Wextra -Werror -Isrc -Isrc/sensor)
clang "${flags[@]}" tests/track.c src/sensor/track.c -o build/$variant/test-track
./build/$variant/test-track
clang "${flags[@]}" -include "$autoconf" \
    tests/live.c src/apple/{encoder,features}.c -o build/$variant/test-live
./build/$variant/test-live
clang "${flags[@]}" -include "$autoconf" \
    tests/geometry.c src/apple/encoder.c -o build/$variant/test-region
./build/$variant/test-region
clang "${flags[@]}" -DCONFIG_TPS43_APPLE_WIDTH_MM=150 -DCONFIG_TPS43_APPLE_HEIGHT_MM=90 \
    tests/geometry.c src/apple/encoder.c -o build/$variant/test-full
./build/$variant/test-full
python probe/test_windows.py
python probe/test_compare.py
