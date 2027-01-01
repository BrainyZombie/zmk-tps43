#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. ./env.sh
export LIBCLANG_PATH="$(xcode-select -p)/usr/lib"
rev=1852a569828aa1f690b21d7665c845a558c07474
test "$(git -C vendor/elan rev-parse HEAD)" = "$rev"
mkdir -p vendor/ble-elan
git -C vendor/elan archive "$rev" | tar -xf - -C vendor/ble-elan
(cd vendor/ble-elan && git apply --no-index ../../ble/lab.patch && cargo test --locked -p ble-hid)
(cd vendor/elan && cargo build --locked -p uf2)
for variant in ble combo; do
    flags=
    if [ "$variant" = combo ]; then flags="--features=keyboard"; fi
    if [ "${1:-}" = console-first ]; then
        flags="$flags --features=console-first"
        variant="$variant-console"
    fi
    # Intentional splitting of feature flags.
    cargo build --locked --manifest-path ble/Cargo.toml --release --target thumbv7em-none-eabihf $flags
    image="build/corne-$variant-v3.uf2"
    build/debug/uf2 convert build/thumbv7em-none-eabihf/release/corne-ble "$image"
    python3 verify.py "$image" --ble
done
