export LAB_ROOT="$(pwd)"
source "$LAB_ROOT/.venv/bin/activate"
export PATH="$LAB_ROOT/.local/dtc/out:$PATH"
export ZEPHYR_SDK_INSTALL_DIR="$LAB_ROOT/.local/zephyr-sdk-0.17.4"
export ZEPHYR_TOOLCHAIN_VARIANT=zephyr
export ZEPHYR_BASE="$LAB_ROOT/.local/zmk/zephyr"
export XDG_CACHE_HOME="$LAB_ROOT/.local/cache"
