#!/bin/bash
set -eu
cd "$(dirname "$0")"
export TPS43_IMAGE=6BR TPS43_PRESSURE=1
exec .work/venv/bin/python pressure.py --live
