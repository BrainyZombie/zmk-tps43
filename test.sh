#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
autoconf="$(python -c 'from image_config import Z; print(Z)')/include/generated/zephyr/autoconf.h"
python verify.py
python tests/arm.py
python -m unittest discover -s tests -p test_control.py
if [[ ${TPS43_IMAGE:-6BR} == 6BL ]]; then exit 0; fi
python tests/usb_host.py
python tests/link.py
python tests/studio.py  # also exercises the stock chords
python tests/sensor.py
flags=(-std=c11 -O1 -g -fsanitize=address,undefined -Wall -Wextra -Werror -Isrc -Isrc/sensor)
clang "${flags[@]}" tests/track.c src/sensor/track.c -o build/mac2/test-track
./build/mac2/test-track
clang "${flags[@]}" -include "$autoconf" \
    tests/live.c src/apple/{encoder,features}.c -o build/mac2/test-live
./build/mac2/test-live
clang "${flags[@]}" -include "$autoconf" \
    tests/geometry.c src/apple/encoder.c -o build/mac2/test-region
./build/mac2/test-region
clang "${flags[@]}" -DCONFIG_TPS43_APPLE_WIDTH_MM=150 -DCONFIG_TPS43_APPLE_HEIGHT_MM=90 \
    tests/geometry.c src/apple/encoder.c -o build/mac2/test-full
./build/mac2/test-full
python probe/test_windows.py
python probe/test_compare.py
