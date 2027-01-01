#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
./build.sh
shasum -a 256 -c images/SHA256SUMS
clang -std=c11 -O1 -g -fsanitize=address,undefined -Wall -Wextra -Werror -Ifirmware/src tests/track.c firmware/src/track.c -o build/test-track
./build/test-track
clang -std=c11 -O1 -g -fsanitize=address,undefined -Wall -Wextra -Werror -Ifirmware/src -include build/right/zephyr/include/generated/zephyr/autoconf.h tests/adaptive.c -o build/test-adaptive
./build/test-adaptive
python -m unittest discover -s tests -p 'test_*.py' -v
./viewer/build.sh --check
"build/TPS43 Fixture.app/Contents/MacOS/TPS43Live" --check
shasum -a 256 -c results/SHA256SUMS
python evidence.py | cmp - results/measurements.txt
shasum -a 256 -c results/adaptive/SHA256SUMS
shasum -a 256 -c results/idle-tuning/SHA256SUMS
shasum -a 256 -c results/configuration/SHA256SUMS
shasum -a 256 -c results/lifecycle/SHA256SUMS
