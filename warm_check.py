"""Deliberate selected board software restart and same-port recovery check."""

import time

from serial import SerialException

from control import PRODUCT, exchange, inventory, opened, require
from image_config import LEFT, VERSION
from link_watch import fields, watch


def session(location):
    devices = [
        d
        for d in inventory()
        if d.get("USB Product Name") == PRODUCT and d.get("locationID") == location
    ]
    require(len(devices) == 1, "Pinned session missing")
    return devices[0]["IORegistryEntryID"]


def restart():
    with opened() as (port, location):
        old = session(location)
        before = exchange(port, "status")
        s = fields(before)
        require(
            (LEFT or (not s["armed"] and not s["contacts"])) and s["up"] > 10000,
            "Need a disarmed, clear board with >10 s uptime",
        )
        print("Before", VERSION, before, flush=True)
        require(exchange(port, "restart") == "RESTART", "Missing ACK")
        print("RESTART acknowledged", flush=True)
    time.sleep(0.6)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            with opened() as (port, after):
                new = session(after)
                line = exchange(port, "status")
        except (SerialException, ValueError):
            time.sleep(0.2)
            continue
        state = fields(line)
        require(
            after == location
            and old != new
            and state["up"] < s["up"]
            and (LEFT or not state["armed"]),
            "Restart not confirmed",
        )
        print("New session, same hardware pin and location", VERSION, line, flush=True)
        return
    raise RuntimeError("No verified CDC return")


if __name__ == "__main__":
    restart()
    if not LEFT:
        watch(10)
