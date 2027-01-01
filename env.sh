export ROOT="$(pwd)"
source "$ROOT/.work/venv/bin/activate"
export PATH="$ROOT/.work/dtc/out:$PATH"
export ZEPHYR_SDK_INSTALL_DIR="$ROOT/.work/zephyr-sdk-0.17.0"
export ZEPHYR_TOOLCHAIN_VARIANT=zephyr
export ZEPHYR_BASE="$ROOT/.work/zmk/zephyr"
export XDG_CACHE_HOME="$ROOT/.work/cache"
