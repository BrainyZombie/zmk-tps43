#!/bin/bash
set -eu
cd "$(dirname "$0")"
source env.sh
python verify.py
python tests/negative.py
clang -std=c11 -g -O1 -Wall -Wextra -Werror -ffp-contract=off -fsanitize=address,undefined \
    -Ifirmware tests/protocol.c firmware/protocol.c -o build/test
build/test >build/frames.bin
echo "51bb0e74b9b5628e9959ace1ef4bc1e8d708c27ca2f07a93c7112497fe6acf9f  build/frames.bin" | shasum -a 256 -c -
python tests/arm.py
sh probe/build.sh
python tests/evidence.py
shasum -a 256 -c images/SHA256SUMS
