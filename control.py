"""Local macOS client for the selected pinned board. No discovery by serial path alone."""

import argparse
import contextlib
import hashlib
import plistlib
import subprocess
import time
import zlib

import serial
from serial.tools import list_ports

from image_config import LEFT, ROOT, VERSION

PIN = ROOT / ".work" / ("left.sha256" if LEFT else "right.sha256")
PRODUCT = "Corne 6B Left" if LEFT else "Corne TPS43 E5"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def walk(root):
    yield root
    for child in root.get("IORegistryEntryChildren", []):
        yield from walk(child)


def inventory():
    # A USB transition may invalidate the tree during ioreg enumeration.
    for attempt in range(4):
        try:
            return plistlib.loads(
                subprocess.check_output(
                    ["ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-l", "-w0"],
                    stderr=subprocess.PIPE,
                )
            )
        except (subprocess.CalledProcessError, plistlib.InvalidFileException):
            if attempt == 3:
                raise
            time.sleep(0.12)


def identify(previous=False, *, combo=False):
    product, pid, classes = (
        ("TPS43 BLE Lab", 5, {2, 10}) if previous else (PRODUCT, 6, {2, 3, 10})
    )
    if LEFT:
        require(not previous, "Wrong role")
        product, pid, classes = (
            "ZMK Lab Console" if combo else PRODUCT,
            3 if combo else 7,
            {2, 10},
        )
    else:
        require(not combo, "Wrong role")
    devices = [
        d
        for d in inventory()
        if (d.get("USB Product Name"), d.get("idVendor"), d.get("idProduct"))
        == (product, 0x1209, pid)
    ]
    require(len(devices) == 1, "Expected exactly one " + product)
    device = devices[0]
    sn = device.get("USB Serial Number", "")
    require(
        len(sn) == 16
        and all(c in "0123456789ABCDEF" for c in sn)
        and hashlib.sha256(sn.encode()).hexdigest() == PIN.read_text().strip(),
        "Selected hardware pin mismatch",
    )
    tree = list(walk(device))
    require(
        {n["bInterfaceClass"] for n in tree if "bInterfaceClass" in n} == classes,
        "USB class mismatch",
    )
    ports = {n["IOCalloutDevice"] for n in tree if "IOCalloutDevice" in n}
    require(len(ports) == 1, "Expected one CDC port")
    name = ports.pop()
    require(
        name.startswith("/dev/cu.usbmodem")
        and any(
            (p.device, p.product, p.vid, p.pid) == (name, product, 0x1209, pid)
            for p in list_ports.comports()
        ),
        "Unexpected CDC port",
    )
    return name, device["locationID"]


def exchange(port, command):
    msg = (port.prefix + command + "\n").encode("ascii")
    require(port.write(msg) == len(msg), "Short write")
    line = port.read_until(b"\n", 512)
    require(line.endswith(b"\n"), "No complete reply")
    if port.prefix == "lab ":
        return line.decode("ascii").strip()
    body, crc = line.rstrip(b"\r\n").rsplit(b" ", 1)
    require(crc == b"%08x" % zlib.crc32(body), "CDC checksum failed")
    return body.decode("ascii")


@contextlib.contextmanager
def opened(previous=False, *, predecessor=None):
    combo = predecessor == "combo"
    name, location = identify(previous, combo=combo)
    with serial.Serial(
        name, 115200, timeout=1, write_timeout=0.5, exclusive=True
    ) as port:
        port.prefix = "lab " if combo else "lab4 " if previous else "e5 "
        time.sleep(0.18)
        port.reset_input_buffer()
        version = exchange(port, "status" if previous or combo else "version")
        if combo:
            require(
                version.startswith("lab2 combo profile=1 "), "Wrong left predecessor"
            )
            require(identify(combo=True) == (name, location), "Left identity changed")
            yield port, location
            return
        require(
            predecessor is None
            if LEFT
            else predecessor
            in (None, "6BR", "5A1", "5A2", "5A3", "5A4", "5A5", "6A9", "6A6"),
            "Unknown predecessor",
        )
        expected = (
            "TPS43/4B4"
            if previous
            else ("TPS43/" + predecessor if predecessor else VERSION)
        )
        require(version == expected, "Unexpected firmware")
        require(identify(previous) == (name, location), "USB identity changed")
        yield port, location


def request(command, previous=False):
    with opened(previous) as (port, location):
        result = exchange(port, command)
        if command in ("restart", "bootloader"):
            require(
                result == ("UF2" if command == "bootloader" else "RESTART"),
                "Unexpected reboot acknowledgement",
            )
        print(result, flush=True)
        return location


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "command",
        choices=[
            "metrics",
            "status",
            "restart",
            "bootloader",
            "pair",
            "arm",
            "disarm",
            "keys",
            "usb",
            "ble",
        ],
    )
    request(p.parse_args().command)
