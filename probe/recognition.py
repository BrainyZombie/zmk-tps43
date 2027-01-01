"""Verify the selected experimental HID tree, without logging addresses."""

import argparse
import plistlib
import subprocess

from control import PRODUCT, identify, inventory, require, walk


def inspect_usb():
    _, location = identify(baseline=False)
    devices = [
        d
        for d in inventory()
        if d.get("locationID") == location
        and d.get("USB Product Name") == PRODUCT
        and (d.get("idVendor"), d.get("idProduct")) == (0x05AC, 0x0265)
    ]
    require(len(devices) == 1, "Pinned USB device changed")
    interfaces = [
        n
        for n in walk(devices[0])
        if n.get("bInterfaceClass") == 3 and n.get("bInterfaceNumber") == 1
    ]
    require(len(interfaces) == 1, "Expected one USB multitouch interface")
    nodes = list(walk(interfaces[0]))
    classes = {n.get("IOObjectClass") for n in nodes}
    require(
        {"AppleMultitouchTrackpadHIDEventDriver", "AppleMultitouchDevice"} <= classes,
        "Missing native USB trackpad driver",
    )
    require(any(n.get("Transport") == "USB" for n in nodes), "Missing USB transport")
    print("Pinned USB interface 1 has the native trackpad driver and device")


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usb", action="store_true")
    if parser.parse_args().usb:
        inspect_usb()
    else:
        inspect()
