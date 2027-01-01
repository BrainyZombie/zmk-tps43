"""Explicit build, verification and CDC identity for one image."""

import os
from pathlib import Path

IMAGE = os.environ.get("TPS43_IMAGE", "6BR")
MINIMUM = {"6BR": 9, "6BL": None, "6A9": 9, "6A6": 6, "5A5": 9}[IMAGE]
VERSION = "TPS43/" + IMAGE
ROOT = Path(__file__).resolve().parent
LEFT = IMAGE == "6BL"
Z = (
    ROOT
    / "build"
    / ("right" if IMAGE == "5A5" else ("left-" if LEFT else "right-") + IMAGE)
    / "zephyr"
)
