"""macOS CDC client. Only talk to the single, HID-free capture image."""

import argparse
import json
import plistlib
import subprocess
import time
from pathlib import Path

import serial
from serial.tools import list_ports

from analyze import checked, export, probe, require


def walk(root):
    yield root
    for child in root.get("IORegistryEntryChildren", []):
        yield from walk(child)


def find():
    devices = plistlib.loads(
        subprocess.check_output(
            ["ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-l", "-w0"]
        )
    )
    match = [
        d
        for d in devices
        if (d.get("USB Product Name"), d.get("idVendor"), d.get("idProduct"))
        == ("TPS43 Capture Lab", 0x1209, 4)
    ]
    require(len(match) == 1, "expected exactly one TPS43 Capture Lab")
    nodes = list(walk(match[0]))
    classes = {n["bInterfaceClass"] for n in nodes if "bInterfaceClass" in n}
    require(classes == {2, 10}, f"unexpected USB interfaces {classes}")
    ports = {n["IOCalloutDevice"] for n in nodes if "IOCalloutDevice" in n}
    require(len(ports) == 1, "ambiguous CDC port")
    name = ports.pop()
    require(
        name.startswith("/dev/cu.usbmodem")
        and any(
            (p.device, p.product, p.vid, p.pid)
            == (name, "TPS43 Capture Lab", 0x1209, 4)
            for p in list_ports.comports()
        ),
        "CDC identity mismatch",
    )
    print(f"TPS43 Capture Lab USB {match[0]['locationID']:#010x}, CDC only", flush=True)
    return name


def ask(port, cmd):
    packet = f"lab3 {cmd}\n".encode("ascii")
    require(port.write(packet) == len(packet), "incomplete command")
    return port.read_until(b"\n", 512)


def run(args):
    if args.command.startswith("run"):
        require(
            args.output and args.output.suffix == ".wire",
            "specify a new --output NAME.wire",
        )
    if args.output:
        for ext in [".wire", ".json", ".jsonl", ".partial"]:
            require(
                not args.output.with_suffix(ext).exists(), "choose a new capture name"
            )
        args.output.parent.mkdir(exist_ok=True, parents=True)
    with serial.Serial(
        find(), 115200, timeout=3, write_timeout=1, exclusive=True
    ) as port:
        time.sleep(0.18)
        version = checked(ask(port, "status"))
        require(version in (["TPS43/4"], ["TPS43/5"], ["TPS43/6"]), "unexpected image")
        if args.command == "status":
            print(*version)
            return
        if args.delay:
            time.sleep(args.delay)
        line = ask(port, args.command)
        fields = checked(line)
        if args.command in ("bootloader", "restart", "vcc"):
            require(
                fields
                == {"bootloader": ["UF2"], "restart": ["RESTART"], "vcc": ["VCC", "1"]}[
                    args.command
                ],
                f"command failed {fields}",
            )
            print(*fields)
            return
        info = probe(fields)
        print(json.dumps(info), flush=True)
        if not args.command.startswith("run") or info["rc"]:
            if args.output:
                with args.output.open("xb") as out:
                    out.write(line)
            require(not info["rc"], "probe failed, capture not started")
            return
        require(int(args.command[3:]) * 1000 == info["period_us"], "period mismatch")
        print("Recording for 12 seconds", flush=True)
        partial = args.output.with_suffix(".partial")
        with partial.open("xb") as out:
            out.write(line)
            port.timeout = 18
            # Buffer reads by chunk to avoid per-byte Python serial latency.
            pending = b""
            for _ in range(3101):
                while b"\n" not in pending:
                    chunk = port.read(max(1, port.in_waiting))
                    require(chunk, "CDC timeout")
                    out.write(chunk)
                    pending += chunk
                    port.timeout = 3
                    require(len(pending) <= 65536, "missing newline")
                row, pending = pending.split(b"\n", 1)
                if row.startswith(b"END "):
                    break
            else:
                raise ValueError("missing footer")
        report = export(partial)
        partial.rename(args.output)
        print(
            json.dumps(
                {k: v for k, v in report.items() if k not in ("contacts", "probe")}
            )
        )
        require(report["stop"] == "complete", "early stop, inspect saved trace")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "status",
            "probe",
            "vcc",
            "run8",
            "run10",
            "run16",
            "sensor-reset",
            "stream",
            "pointer-zero",
            "pointer-default",
            "bootloader",
            "restart",
        ],
    )
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--delay", type=float, default=0)
    run(parser.parse_args())
