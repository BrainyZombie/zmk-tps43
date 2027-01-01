"""Focused cable-free test for a battery-powered right board. No flash or reset."""

import plistlib
import subprocess
import time
from pathlib import Path

from control import PRODUCT, exchange, opened, require, walk
from hold import guide, observe
from recognition import inspect

BUILD = Path("build")


def ble_pad_present():
    raw = subprocess.check_output(
        ["ioreg", "-a", "-r", "-l", "-w0", "-c", "IOHIDUserDevice"],
        stderr=subprocess.PIPE,
    )
    return any(
        d.get("Product") == PRODUCT
        and d.get("Transport") == "Bluetooth Low Energy"
        and d.get("PrimaryUsagePage") == 1
        and d.get("PrimaryUsage") == 2
        for d in plistlib.loads(raw)
    )


def usb_present():
    raw = subprocess.check_output(
        ["ioreg", "-a", "-p", "IOUSB", "-l", "-w0"], stderr=subprocess.PIPE
    )
    root = plistlib.loads(raw)
    require(
        isinstance(root, dict) and root.get("IORegistryEntryChildren"),
        "Invalid USB inventory",
    )
    return any(
        (n.get("USB Product Name"), n.get("idVendor"), n.get("idProduct"))
        == (PRODUCT, 0x1209, 6)
        for n in walk(root)
    )


def focused():
    stamp, label = (BUILD / "focus.txt").read_text().split()
    return abs(time.time() - float(stamp)) < 0.6 and label in ("A", "B")


def wait_usb(want, seconds):
    deadline = time.monotonic() + seconds
    ok = 0
    while time.monotonic() < deadline:
        if not want and not focused():
            raise RuntimeError("Probe lost focus before unplug")
        try:
            ok = ok + 1 if usb_present() == want else 0
        except (subprocess.CalledProcessError, plistlib.InvalidFileException):
            ok = 0
        if ok == 2:
            return time.monotonic()
        time.sleep(0.25)
    raise TimeoutError("USB transition timed out")


def disarm():
    for _ in range(10):
        try:
            with opened() as (port, _):
                require(exchange(port, "disarm") == "DISARM", "Check disarm manually")
                time.sleep(0.35)
                after = exchange(port, "status")
                print("USB restored", round(time.monotonic(), 3), flush=True)
                print("After", after, flush=True)
                require(after.startswith("armed=0 "), "Disarm unconfirmed")
                guide("Touch disarmed   ·   Return to chat with ⌘Tab.")
                return
        except (
            OSError,
            ValueError,
            subprocess.CalledProcessError,
            plistlib.InvalidFileException,
        ):
            time.sleep(0.5)
    raise RuntimeError("Disarm unconfirmed. Reconnect right USB and check status.")


def trial(path):
    inspect()
    require(usb_present(), "Start with USB connected")
    guide("Keep USB connected and lift all fingers until instructed.")
    subprocess.run(["open", str(BUILD / "TPS43 Probe.app")], check=True)
    time.sleep(1)
    armed = False
    try:
        with opened() as (port, _):
            observe(
                port,
                "Ready",
                lambda s: (
                    s["sub"]
                    and s["ble"]
                    and s["sec"] >= 2
                    and s["mtu"] >= 59
                    and not s["contacts"]
                    and not s["armed"]
                ),
            )
            armed = True
            require(exchange(port, "arm") == "ARM requested", "Arm failed")
            observe(
                port,
                "Before",
                lambda s: s["armed"] and s["sync"] and not s["contacts"],
                5,
            )
        guide(
            "Unplug only the RIGHT USB cable now. Leave battery power on.\nKeep the TPS43 clear until the next prompt."
        )
        start = wait_usb(False, 120)
        print("USB absent", round(start, 3), flush=True)
        guide("USB disconnected   ·   Checking the BLE link. Keep the pad clear.")
        for _ in range(10):
            time.sleep(0.5)
            if usb_present():
                raise RuntimeError("USB returned before BLE could be checked")
            if not ble_pad_present():
                print("BLE HID disappeared while detached", flush=True)
                return
        inspect()
        with (
            (path / "contacts.log").open("x") as out,
            subprocess.Popen(
                [str(BUILD / "contacts"), "150", "--tps43"],
                stdout=subprocess.DEVNULL,
                stderr=out,
            ) as proc,
        ):
            try:
                time.sleep(0.4)
                require(
                    proc.poll() is None and not usb_present() and focused(),
                    "Probe or link unavailable",
                )
                start = time.monotonic()
                guide(
                    "Battery test   ·   Use only the right TPS43\nMove one finger, add another to scroll. Try pinch, spread and three taps.\nThen lift all fingers and plug the right USB cable back in to disarm."
                )
                print("Test start", round(start, 3), flush=True)
                stop = start
                check_link = start + 2
                while (
                    time.monotonic() - start < 120 and focused() and proc.poll() is None
                ):
                    if usb_present():
                        break
                    stop = time.monotonic()
                    if stop >= check_link:
                        if not ble_pad_present():
                            print("Lost E5 BLE HID during USB absence", flush=True)
                            break
                        check_link = stop + 2
                    time.sleep(0.3)
                print("Last verified USB absence", round(stop, 3), flush=True)
                with (path / "events.log").open("x") as log:
                    for line in (BUILD / "events.log").read_text().splitlines():
                        if start <= float(line.split()[0]) <= stop:
                            print(line, file=log)
            finally:
                proc.terminate()
    finally:
        if armed:
            guide("Lift all fingers. Plug the right USB cable back in now to disarm.")
            try:
                wait_usb(True, 120)
            finally:
                disarm()


if __name__ == "__main__":
    require((BUILD / "contacts").is_file(), "Build the contact observer first")
    path = BUILD / time.strftime("battery-%Y%m%d-%H%M%S")
    path.mkdir()
    print(path, flush=True)
    trial(path)
