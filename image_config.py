"""One validated profile for the build, linked tests and pinned client."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMAGE = os.environ.get("TPS43_IMAGE", "6BR")
if IMAGE not in ("6BR", "6BL"):
    raise ValueError("Select 6BR or 6BL")
LEFT = IMAGE == "6BL"
BASELINE = "TPS43/" + IMAGE
MAC1 = BASELINE + "-mac1"
MAC2 = BASELINE + "-mac2"


def flag(name, default):
    value = os.environ.get("TPS43_" + name, str(int(default)))
    if value not in ("0", "1"):
        raise ValueError(f"TPS43_{name} requires 0 or 1")
    return value == "1"


PROFILE = os.environ.get("TPS43_PROFILE", "experiment")
if PROFILE not in ("experiment", "daily"):
    raise ValueError("Select TPS43_PROFILE=experiment or daily")
DAILY = PROFILE == "daily"
PRESSURE = flag("PRESSURE", not DAILY and not LEFT)
RECOVERY = flag("RECOVERY", not DAILY)
STUDIO = flag("STUDIO", not LEFT)
if PRESSURE and (LEFT or DAILY):
    raise ValueError("Pressure is for experimental 6BR only")
if LEFT and STUDIO:
    raise ValueError("Studio is for 6BR only")
if not DAILY and (not RECOVERY or (not LEFT and not STUDIO)):
    raise ValueError("Experiments require recovery and the standard role interfaces")

USB = not LEFT or RECOVERY
CDC = ["recovery"] if RECOVERY else []
if STUDIO:
    CDC.append("studio")
VARIANT = "press1" if PRESSURE else "mac2"
if DAILY:
    VARIANT = "daily"
    if not LEFT and not STUDIO:
        VARIANT += "-no-studio"
    if RECOVERY:
        VARIANT += "-recovery"
VERSION = BASELINE + "-" + VARIANT
BUILD = ROOT / "build" / "cleanup" / VARIANT
Z = BUILD / IMAGE / "zephyr"


if __name__ == "__main__":
    side = "left" if LEFT else "right"
    fragments = ["6b", f"6b-{side}"]
    overlays = [f"6b-{side}", *CDC]
    if not LEFT:
        fragments.extend(["sensor", "studio" if STUDIO else "saved-keymap"])
    if DAILY:
        fragments.append("daily")
    if PRESSURE:
        fragments.append("pressure")
    if RECOVERY:
        fragments.append("recovery")
        if LEFT:
            fragments.append("left-usb")
    if not USB:
        fragments.append("no-usb")
    cfg = ROOT / "examples/corne"
    print(BUILD / IMAGE)
    print("corne_" + side)
    print(";".join(str(cfg / (name + ".conf")) for name in fragments))
    print(";".join(str(cfg / (name + ".overlay")) for name in overlays))
