"""Default to the installed right probe and left mac2. Keep rollback builds separate."""

import os
from pathlib import Path

IMAGE = os.environ.get("TPS43_IMAGE", "6BR")
if IMAGE not in ("6BR", "6BL"):
    raise ValueError("Select 6BR or 6BL")
LEFT = IMAGE == "6BL"
BASELINE = "TPS43/" + IMAGE
MAC1 = BASELINE + "-mac1"
MAC2 = BASELINE + "-mac2"
PRESSURE = os.environ.get("TPS43_PRESSURE", "0" if LEFT else "1")
if PRESSURE not in ("0", "1") or (LEFT and PRESSURE == "1"):
    raise ValueError("TPS43_PRESSURE=1 is for 6BR only")
VARIANT = "press1" if PRESSURE == "1" else "mac2"
VERSION = BASELINE + "-" + VARIANT
ROOT = Path(__file__).resolve().parent
Z = ROOT / "build" / VARIANT / IMAGE / "zephyr"
