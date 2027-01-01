"""Test right-board power continuity without requesting a finger lift."""

import plistlib
import subprocess
import time

from battery import BUILD, disarm, focused, usb_present, wait_usb
from control import PRODUCT, exchange, opened, require
from hold import guide
from recognition import inspect


def hid_session():
    raw = subprocess.check_output(
        ["ioreg", "-a", "-r", "-l", "-w0", "-c", "IOHIDUserDevice"],
        stderr=subprocess.PIPE,
    )
    return frozenset(
        d["IORegistryEntryID"]
        for d in plistlib.loads(raw)
        if d.get("Product") == PRODUCT and d.get("Transport") == "Bluetooth Low Energy"
    )


def status(port):
    return {
        k: int(v) for k, v in (x.split("=") for x in exchange(port, "status").split())
    }


def run(path):
    inspect()
    baseline = hid_session()
    require(len(baseline) == 4 and usb_present(), "Check E5 and USB")
    guide(
        "Battery test   ·   Leave USB connected until the prompt. No finger lift required."
    )
    subprocess.run(["open", str(BUILD / "TPS43 Probe.app")], check=True)
    time.sleep(1)
    armed = False
    try:
        with opened() as (port, _):
            s = status(port)
            require(
                focused()
                and s["ble"]
                and s["sec"] >= 2
                and s["sub"]
                and not s["armed"],
                "Check probe focus and link",
            )
            if not s["contacts"]:
                armed = True
                require(exchange(port, "arm") == "ARM requested", "Arm failed")
                time.sleep(0.6)
                if not status(port)["sync"]:
                    require(exchange(port, "disarm") == "DISARM", "Check disarm")
                    armed = False
            s = status(port)
            print("Before", s, flush=True)
            before = time.monotonic()
        guide(
            ("Touch armed" if armed else "Power only, touch disarmed")
            + "   ·   Keep one finger on the TPS43.\nUnplug the RIGHT USB cable now. Keep that finger down throughout.\nWait for the reconnect prompt."
        )
        wait_usb(False, 120)
        start = time.monotonic()
        print("USB absent", round(start, 3), flush=True)
        probes = 0
        changed = False
        with (path / "contacts.log").open("x") as out:
            proc = None
            try:
                if armed:
                    proc = subprocess.Popen(
                        [str(BUILD / "contacts"), "45", "--tps43"],
                        stdout=subprocess.DEVNULL,
                        stderr=out,
                    )
                stop = start
                while stop - start < 15 and focused() and not usb_present():
                    session = hid_session()
                    probes += 1
                    stop = time.monotonic()
                    if session != baseline:
                        changed = True
                        break
                    task = (
                        "Slide the same finger gently if comfortable. No need to lift."
                        if armed
                        else "Power check only. No need to move or lift."
                    )
                    guide(
                        f"USB absent   ·   BLE present   ·   {max(1, 15 - int(stop - start))} seconds remaining\n{task}\nKeep USB unplugged until the reconnect prompt."
                    )
                    time.sleep(0.35)
                print(
                    "Last USB absence",
                    round(stop, 3),
                    "duration",
                    round(stop - start, 2),
                    "HID samples",
                    probes,
                    "same session throughout",
                    not changed,
                    flush=True,
                )
                with (path / "events.log").open("x") as f:
                    for line in (BUILD / "events.log").read_text().splitlines():
                        if start <= float(line.split()[0]) <= stop:
                            print(line, file=f)
            finally:
                if proc:
                    proc.terminate()
                    proc.wait()
    finally:
        guide(
            "Reconnect the right USB cable now. Keep your finger down.\nWait for the result before returning to chat."
        )
        try:
            wait_usb(True, 120)
        finally:
            if armed:
                disarm()
        with opened() as (port, _):
            after = status(port)
            print("After", after, flush=True)
            elapsed = round((time.monotonic() - before) * 1000)
            print(
                "Wall ms",
                elapsed,
                "uptime delta ms",
                after["up"] - s["up"],
                "valid delta",
                after["valid"] - s["valid"],
                flush=True,
            )
            require(not after["armed"], "Check disarm manually")
        guide("USB back   ·   Touch disarmed   ·   Return to chat with ⌘Tab.")


if __name__ == "__main__":
    path = BUILD / time.strftime("battery-hold-%Y%m%d-%H%M%S")
    path.mkdir()
    print(path, flush=True)
    run(path)
