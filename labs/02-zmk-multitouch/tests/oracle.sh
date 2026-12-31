#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
export CARGO_HOME="$PWD/.local/cargo" CARGO_TARGET_DIR="$PWD/build/oracle"
export PATH="$PWD/../01-usb-multitouch/.tools/rustup/toolchains/1.98.1-aarch64-apple-darwin/bin:$PATH"
cargo run --locked --manifest-path tests/oracle/Cargo.toml >build/oracle.bin
cmp build/oracle.bin build/frames.bin
shasum -a256 build/{oracle,frames}.bin
