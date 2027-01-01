#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./env.sh
revision=1852a569828aa1f690b21d7665c845a558c07474
if [ ! -d vendor/elan ]; then
    git clone --no-checkout https://github.com/coelacant1/ELAN-Magic-Trackpad.git vendor/elan
    git -C vendor/elan checkout --detach "$revision"
fi
test "$(git -C vendor/elan rev-parse HEAD)" = "$revision"
cargo test --locked --lib
cargo build --release --locked --target thumbv7em-none-eabihf
(cd vendor/elan && cargo test --locked -p personality-magic-trackpad && cargo build --locked -p uf2)
build/debug/uf2 convert build/thumbv7em-none-eabihf/release/corne-pad build/corne-usb-v1.uf2
python3 verify.py build/corne-usb-v1.uf2
