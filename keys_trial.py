"""Guided, human-only Corne key test. No system-wide hooks and no key injection."""

import argparse
import shutil
import subprocess
import time
from pathlib import Path

from control import exchange, opened, require
from hold import guide
from image_config import IMAGE
from link_watch import fields
from recognition import inspect

BUILD = Path("build")


def check(port, route):
    stamp, label = (BUILD / "focus.txt").read_text().split()
    require(
        label in ("A", "B") and abs(time.time() - float(stamp)) < 0.45,
        "Probe lost focus",
    )
    s = fields(exchange(port, "status"))
    require(
        not s["armed"] and s["sec"] >= 2 and s["sub"] and s["ble"] == (route == "ble"),
        "Unexpected route or subscription",
    )
    k = fields(exchange(port, "keys"))
    require(k["split_sec"] >= 2, "Split unavailable")
    return k


def test(both, routes):
    require(IMAGE == "6BR", "Select 6BR")
    inspect()
    guide("Keep keys and touch clear. Center the pointer in the grid.")
    subprocess.run(["open", str(BUILD / "TPS43 Probe.app")], check=True)
    time.sleep(4)
    with opened() as (port, _):
        before = check(port, "ble")
        start = time.monotonic()
        print("before", before, flush=True)
        try:
            steps = (
                [
                    (
                        "ble",
                        22,
                        "Tap Y U I O P, then H J K L, then N M. Release each.\nKeep both thumbs clear for now.",
                    ),
                    (
                        "ble",
                        25,
                        "Hold LEFT Shift, tap RIGHT J, then release both.\nHold LEFT Lower, tap RIGHT Y for 6. Release. Hold RIGHT Raise, tap LEFT Q for !. Release.",
                    ),
                    ("usb", 12, "Tap A J S K. Release each. Wait for the BLE prompt."),
                    ("ble", 12, "Tap A J S K again. Release each."),
                ]
                if both
                else [
                    (
                        "ble",
                        24,
                        "Find A and Q on the diagram. Try each with a single tap.\nHold left Shift and tap A. Release both. Hold Lower and tap Q, then release both.",
                    ),
                    ("usb", 14, "Tap A S D F G once each, then release all keys."),
                    ("ble", 14, "Tap A S D F G once each, then release all keys."),
                ]
            )
            if routes:
                steps = [
                    (
                        route,
                        16,
                        "Tap A J S K, then H J K L. Release each.\nWait for both USB and BLE. Stay in the grid until Test ended.",
                    )
                    for route in ("usb", "ble")
                ]
            for route, seconds, text in steps:
                guide("Release all keys. Checking " + route.upper() + " routing.")
                require(exchange(port, route) == "ROUTE requested", "Route rejected")
                time.sleep(1)
                initial = check(port, route)
                then = time.monotonic()
                while time.monotonic() - then < seconds:
                    last = check(port, route)
                    guide(
                        f"[keys]   {route.upper()}   ·   {seconds - int(time.monotonic() - then)} seconds left\n{text}"
                    )
                    time.sleep(0.09)
                print(
                    route,
                    then,
                    time.monotonic(),
                    "local edges",
                    last["local"] - initial["local"],
                    "remote edges",
                    last["remote"] - initial["remote"],
                    flush=True,
                )
                guide("Release all keys and wait.")
                time.sleep(2)
        finally:
            require(exchange(port, "ble") == "ROUTE requested", "Restore BLE manually")
            guide("Test ended. Release all keys. Return with ⌘Tab.")
            time.sleep(0.7)
            print("after", exchange(port, "keys"), exchange(port, "status"), flush=True)
            path = BUILD / f"keys-{int(start)}.log"
            shutil.copyfile(BUILD / "events.log", path)
            print(path)


def view():
    """Free practice in the focused probe. No route changes, reset, or touch arm."""
    require(IMAGE == "6BR", "Select 6BR")
    with opened() as (port, _):
        require(not fields(exchange(port, "status"))["armed"], "Disarm first")
        require(fields(exchange(port, "keys"))["split_sec"] >= 2, "Split unavailable")
    guide(
        "[keys] Key map   ·   Try the letter switches. ⌘Tab to leave.\nAvoid Lower + Ctrl, which clears the Mac bond."
    )
    subprocess.run(["open", str(BUILD / "TPS43 Probe.app")], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--view",
        action="store_true",
        help="Show the split map without switching routes",
    )
    parser.add_argument(
        "--both", action="store_true", help="Both Corne bodies and cross-half modifiers"
    )
    parser.add_argument(
        "--routes", action="store_true", help="Short both-half routing retry"
    )
    args = parser.parse_args()
    if args.view:
        view()
    else:
        test(args.both, args.routes)
