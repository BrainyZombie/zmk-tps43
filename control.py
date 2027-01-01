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

from image_config import BASELINE, LEFT, ROOT, VERSION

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


def fields(line):
    return {
        key: int(value) for key, value in (pair.split("=") for pair in line.split())
    }


def recovery_port(tree, *, baseline):
    ports = {n["IOCalloutDevice"] for n in tree if "IOCalloutDevice" in n}
    # Both tagged roles and the new left have only recovery. On the Studio
    # right, match the first CDC function by USB interface, never port suffix.
    if LEFT or baseline:
        require(len(ports) == 1, "Expected one CDC port")
        return ports.pop()
    require(len(ports) in (1, 2), "Unexpected CDC ports")
    functions = []
    for first in (0, 3):
        matches = {
            entry["IOCalloutDevice"]
            for node in tree
            if (node.get("bInterfaceNumber"), node.get("bInterfaceClass"))
            in ((first, 2), (first + 1, 10))
            for entry in walk(node)
            if "IOCalloutDevice" in entry
        }
        if first and not matches:
            continue  # The Studio port need not be available to recover.
        require(len(matches) == 1, "Ambiguous CDC interface")
        functions.append(matches.pop())
    require(
        len(functions) == len(ports) and set(functions) == ports,
        "CDC interface mismatch",
    )
    return functions[0]


def identify(*, baseline):
    pid, classes = (7, {2, 10}) if LEFT else (6, {2, 3, 10})
    devices = [
        d
        for d in inventory()
        if (d.get("USB Product Name"), d.get("idVendor"), d.get("idProduct"))
        == (PRODUCT, 0x1209, pid)
    ]
    require(len(devices) == 1, "Expected exactly one " + PRODUCT)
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
    name = recovery_port(tree, baseline=baseline)
    require(
        name.startswith("/dev/cu.usbmodem")
        and any(
            (p.device, p.product, p.vid, p.pid) == (name, PRODUCT, 0x1209, pid)
            for p in list_ports.comports()
        ),
        "Unexpected CDC port",
    )
    return name, device["locationID"]


def exchange(port, command):
    msg = ("e5 " + command + "\n").encode("ascii")
    require(port.write(msg) == len(msg), "Short write")
    line = port.read_until(b"\n", 512)
    require(line.endswith(b"\n"), "No complete reply")
    body, crc = line.rstrip(b"\r\n").rsplit(b" ", 1)
    require(crc == b"%08x" % zlib.crc32(body), "CDC checksum failed")
    return body.decode("ascii")


@contextlib.contextmanager
def opened(*, baseline=False):
    name, location = identify(baseline=baseline)
    with serial.Serial(
        name, 115200, timeout=1, write_timeout=0.5, exclusive=True
    ) as port:
        time.sleep(0.18)
        port.reset_input_buffer()
        expected = BASELINE if baseline else VERSION
        require(exchange(port, "version") == expected, "Unexpected firmware")
        require(identify(baseline=baseline) == (name, location), "USB identity changed")
        yield port, location


def request(command, *, baseline=False):
    with opened(baseline=baseline) as (port, location):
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
    p.add_argument(
        "--baseline", action="store_true", help="Expect the tagged 6B firmware"
    )
    args = p.parse_args()
    request(args.command, baseline=args.baseline)
