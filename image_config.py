"""Explicit build, verification and CDC identity for one right image."""

import os
from pathlib import Path

IMAGE = os.environ.get("TPS43_IMAGE", "6A9")
MINIMUM = {"6A9": 9, "6A6": 6, "5A5": 9}[IMAGE]
VERSION = "TPS43/" + IMAGE
ROOT = Path(__file__).resolve().parent
Z = ROOT / "build" / ("right" if IMAGE == "5A5" else "right-" + IMAGE) / "zephyr"
