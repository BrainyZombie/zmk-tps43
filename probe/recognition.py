"""Verify only the experimental BLE HID tree, without logging addresses."""

import plistlib
import subprocess

from control import PRODUCT, walk


def inspect():
    name = PRODUCT
    raw = subprocess.check_output(
        ["ioreg", "-a", "-r", "-l", "-w0", "-c", "IOHIDUserDevice"]
    )
    roots = [
        r
        for r in plistlib.loads(raw)
        if r.get("Product") == name and r.get("Transport") == "Bluetooth Low Energy"
    ]
    locations = set()
    usages = set()
    classes = set()
    for root in roots:
        loc = root["LocationID"] & 0xFFFFFFFF
        locations.add(loc)
        usage = (root["PrimaryUsagePage"], root["PrimaryUsage"])
        usages.add(usage)
        types = [
            n["IOObjectClass"]
            for n in walk(root)
            if not n["IOObjectClass"].endswith("UserClient")
        ]
        classes.update(types)
        print(f"usage={usage} {' > '.join(types)}")
        if root["VendorID"] != 76 or root["ProductID"] != 0x265:
            raise SystemExit("Unexpected BLE PnP identity")
    expected = {(65280, 11), (1, 2), (65280, 13)}
    expected.add((1, 6))
    if len(locations) != 1 or usages != expected or len(roots) != len(expected):
        raise SystemExit("Expected all lab HID interfaces at one BLE location")
    if (
        not {"AppleMultitouchTrackpadHIDEventDriver", "AppleMultitouchDevice"}
        <= classes
    ):
        raise SystemExit("No native driver in the lab subtree")
    print("Native trackpad verified on one BLE location")


if __name__ == "__main__":
    inspect()
