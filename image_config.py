"""Separate macOS candidates from the two tagged, installed 6B images."""

import os
from pathlib import Path

IMAGE = os.environ.get("TPS43_IMAGE", "6BR")
if IMAGE not in ("6BR", "6BL"):
    raise ValueError("Select 6BR or 6BL")
LEFT = IMAGE == "6BL"
BASELINE = "TPS43/" + IMAGE
MAC1 = BASELINE + "-mac1"
VERSION = BASELINE + "-mac2"
ROOT = Path(__file__).resolve().parent
Z = ROOT / "build" / "mac2" / IMAGE / "zephyr"
