#!/bin/bash
# Portable subset of the archived tests. No boards or raw capture files required.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
flags=(-std=c11 -Wall -Wextra -Werror)
(
    cd 02-zmk-multitouch
    clang "${flags[@]}" -ffp-contract=off -Ifirmware tests/protocol.c firmware/protocol.c -o "$tmp/protocol"
    "$tmp/protocol" > "$tmp/frames.bin"
    cd "$tmp"
    echo '51bb0e74b9b5628e9959ace1ef4bc1e8d708c27ca2f07a93c7112497fe6acf9f  frames.bin' | shasum -a 256 -c -
)
for lab in 03-tps43-capture 04-ble-transport; do
    (
        cd "$lab"
        clang "${flags[@]}" -Ifirmware/src tests/track.c firmware/src/track.c -o "$tmp/track"
        "$tmp/track"
    )
done
(cd 03-tps43-capture && PYTHONPATH=. python3 tests/check_axes.py)
(
    cd 04-ble-transport
    python3 -m unittest discover -s tests -p 'test_*.py'
    python3 evidence.py | cmp - results/measurements.txt
)
