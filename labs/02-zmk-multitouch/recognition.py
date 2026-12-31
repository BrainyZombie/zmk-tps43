"""Capture only the lab HID records. Ignore the built-in and other Bluetooth devices."""
import argparse
import plistlib
import subprocess
from lab import walk


def inspect(stage):
    name = "ZMK Pad Lab" if stage=="pad" else "ZMK Combo Lab"
    listing = subprocess.check_output(["hidutil","list"],text=True)
    print("\n".join(line for line in listing.splitlines() if name in line or "VendorID" in line))
    raw = subprocess.check_output(["ioreg","-a","-r","-l","-w0","-c","IOHIDUserDevice"])
    roots = [r for r in plistlib.loads(raw) if r.get("Product")==name and
             r.get("Transport")=="Bluetooth Low Energy"]
    locations=set()
    usages=set()
    classes=set()
    for root in roots:
        loc=root["LocationID"] & 0xffffffff
        locations.add(loc)
        usage=(root["PrimaryUsagePage"],root["PrimaryUsage"])
        usages.add(usage)
        types=[n["IOObjectClass"] for n in walk(root) if not n["IOObjectClass"].endswith("UserClient")]
        classes.update(types)
        print(f"{loc:#010x} usage={usage} {' > '.join(types)}")
        if root["VendorID"]!=76 or root["ProductID"]!=0x265:
            raise SystemExit("Unexpected BLE PnP identity")
    expected={(65280,11),(1,2),(65280,13)}
    if stage=="combo":
        expected.add((1,6))
    if len(locations)!=1 or usages!=expected or len(roots)!=len(expected):
        raise SystemExit("Expected all lab HID interfaces at one BLE location")
    if not {"AppleMultitouchTrackpadHIDEventDriver","AppleMultitouchDevice"} <= classes:
        raise SystemExit("No native driver in the lab subtree")
    print("Native trackpad verified on one BLE location")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["pad","combo"])
    inspect(parser.parse_args().stage)
