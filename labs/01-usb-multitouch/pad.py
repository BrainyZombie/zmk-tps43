"""One-shot USB lab control. No background process, key events, or mouse injection."""
import argparse
import os
import plistlib
import select
import subprocess
import termios
import time
import tty

def subtree(node):
    yield node
    for child in node.get("IORegistryEntryChildren", []):
        yield from subtree(child)

def find_port(ble=False):
    raw = subprocess.check_output(["ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-l", "-w0"])
    devices = plistlib.loads(raw) if raw.strip() else []
    serial, vid, pid = ("CORNEBLE0001", 0x1209, 2) if ble else ("CORNEPAD0001", 0x05ac, 0x0265)
    matches = [d for d in devices if d.get("USB Serial Number") == serial
               and d.get("idVendor") == vid and d.get("idProduct") == pid]
    if len(matches) != 1:
        raise SystemExit("Expected exactly one connected Corne USB test device.")
    nodes = list(subtree(matches[0]))
    if ble:
        if any(n.get("bInterfaceClass") == 3 for n in nodes):
            raise SystemExit("Unexpected USB HID interface in BLE test.")
        print("USB console only, no USB HID interface")
    for name in (() if ble else ("AppleMultitouchTrackpadHIDEventDriver", "AppleMultitouchDevice")):
        print(name, "attached" if any(n.get("IOObjectClass")==name for n in nodes) else "absent")
    ports = [n["IOCalloutDevice"] for n in nodes if "IOCalloutDevice" in n]
    if len(ports) != 1 or not ports[0].startswith("/dev/cu.usbmodem"):
        raise SystemExit("Expected one USB test console.")
    return ports[0]

def transact(fd, command):
    msg = f"pad {command}\n".encode("ascii")
    if os.write(fd, msg) != len(msg):
        raise SystemExit("Short command write.")
    deadline = time.monotonic()+4
    result = bytearray()
    while b"\n" not in result:
        if not select.select([fd], [], [], max(0, deadline-time.monotonic()))[0]:
            raise SystemExit("No response from test firmware.")
        chunk = os.read(fd, 64)
        if not chunk:
            raise SystemExit("Device disconnected.")
        result.extend(chunk)
    return result.strip().decode("ascii")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ble", action="store_true", help="use the BLE firmware's serial test console")
    parser.add_argument("command", nargs="?", default="status",
        choices=["status","scroll","reverse","spread","pinch","peek","left","right","overlap","bootloader","pair","start","diag"])
    args = parser.parse_args()
    cmd = args.command
    fd = os.open(find_port(args.ble), os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        old = termios.tcgetattr(fd)
        tty.setraw(fd)
        try:
            status = transact(fd, "status")
            print(status)
            if cmd == "status":
                return
            if args.ble:
                if not status.startswith(("corne-ble-v1 ", "corne-combo-v1 ")):
                    raise SystemExit("Unexpected test build.")
                if cmd in ("start","diag"):
                    print(transact(fd, cmd))
                    return
                if cmd in ("bootloader", "pair"):
                    os.write(fd, f"pad {cmd}\n".encode("ascii"))
                    termios.tcdrain(fd)
                    return
                if not status.endswith(" linked"):
                    raise SystemExit("Waiting for an encrypted BLE connection.")
                if cmd == "overlap" and not status.startswith("corne-combo-v1 "):
                    raise SystemExit("Use the keyboard build for overlap.")
            elif cmd in ("bootloader", "pair", "overlap", "start"):
                raise SystemExit("BLE build required.")
            elif status != "corne-usb-v1 feature-read":
                raise SystemExit("The host has not read multitouch features.")
            response = transact(fd, cmd)
            print(response)
            if response != ("queued" if args.ble else "sent"):
                raise SystemExit(1)
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, old)
    finally:
        os.close(fd)

if __name__ == "__main__":
    main()
