#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
python verify.py
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -Ifirmware/src tests/track.c firmware/src/track.c -o build/test-track
build/test-track
python tests/arm.py
PYTHONPATH=. python tests/test.py
python analyze.py build/simulated.wire >build/simulated-report.txt
PYTHONPATH=. python tests/hardware.py
python evidence.py >build/measurements.txt
python replay.py
PYTHONPATH=. python tests/viewer.py
PYTHONPATH=. python tests/fast.py
python compare.py >build/fast-comparison.txt
PYTHONPATH=. python tests/check_axes.py
