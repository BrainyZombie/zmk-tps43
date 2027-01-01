"""macOS CDC client. Only talk to the single, HID-free capture image."""

import argparse
import contextlib
import hashlib
import plistlib
import subprocess
import sys
import time
from pathlib import Path

import serial
from serial.tools import list_ports

from wire import checked, require

PIN = Path(__file__).resolve().parent / ".local/right.sha256"


def walk(root):
    yield root
    for child in root.get("IORegistryEntryChildren", []):
        yield from walk(child)


def find(v6=False):
    product, pid = ("TPS43 Capture Lab", 4) if v6 else ("TPS43 BLE Lab", 5)
    devices = plistlib.loads(
        subprocess.check_output(
            ["ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-l", "-w0"]
        )
    )
    match = [
        d
        for d in devices
        if (d.get("USB Product Name"), d.get("idVendor"), d.get("idProduct"))
        == (product, 0x1209, pid)
    ]
    require(len(match) == 1, f"Expected one {product}")
    nodes = list(walk(match[0]))
    classes = {n["bInterfaceClass"] for n in nodes if "bInterfaceClass" in n}
    require(classes == {2, 10}, f"unexpected USB interfaces {classes}")
    ports = {n["IOCalloutDevice"] for n in nodes if "IOCalloutDevice" in n}
    require(len(ports) == 1, "ambiguous CDC port")
    name = ports.pop()
    require(
        name.startswith("/dev/cu.usbmodem")
        and any(
            (p.device, p.product, p.vid, p.pid) == (name, product, 0x1209, pid)
            for p in list_ports.comports()
        ),
        "CDC identity mismatch",
    )
    sn = match[0].get("USB Serial Number", "")
    require(
        len(sn) == 16 and all(x in "0123456789ABCDEF" for x in sn),
        "Missing hardware serial",
    )
    digest = hashlib.sha256(sn.encode()).hexdigest()
    if not v6 or PIN.exists():
        require(
            PIN.exists() and PIN.read_text().strip() == digest,
            "Right controller pin missing or different",
        )
    print(f"{product} USB {match[0]['locationID']:#010x}, CDC only", file=sys.stderr)
    return name, digest


def send(port, cmd, v6=False):
    packet = (("lab3 " if v6 else "lab4 ") + cmd + "\n").encode("ascii")
    require(port.write(packet) == len(packet), "Incomplete command")


@contextlib.contextmanager
def opened(v6=False, recovery=False):
    name, digest = find(v6)
    with serial.Serial(
        name, 115200, timeout=1, write_timeout=0.5, exclusive=True
    ) as port:
        time.sleep(0.18)
        port.reset_input_buffer()
        send(port, "status", v6)
        expect = [["TPS43/6"]] if v6 else [["TPS43/4B4"], ["TPS43/4B5"], ["TPS43/4B6"]]
        if recovery and not v6:
            expect.extend([["TPS43/4B1"], ["TPS43/4B2"], ["TPS43/4B3"]])
        version = checked(port.read_until(b"\n", 512))
        require(version in expect, "Unexpected image")
        port.lab_version = version[0]
        if v6 and not PIN.exists():
            with PIN.open("x") as f:
                f.write(digest + "\n")
        yield port


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=["pin-confirmed-right-v6", "status", "stop", "restart", "bootloader"],
    )
    cmd = parser.parse_args().command
    with opened(cmd == "pin-confirmed-right-v6", recovery=True) as port:
        if cmd == "pin-confirmed-right-v6":
            print("Verified and pinned right TPS43/6")
        elif cmd == "status":
            print(port.lab_version)
        else:
            send(port, cmd)
            ack = checked(port.read_until(b"\n", 512))
            require(
                ack
                == [{"stop": "STOP", "restart": "RESTART", "bootloader": "UF2"}[cmd]],
                "Unexpected acknowledgement",
            )
            print(*ack)
