"""One CDC reader and one CoreBluetooth callback pipe. No rendering in the capture path."""

import base64
import contextlib
import json
import os
import secrets
import select
import struct
import sys
import time
from pathlib import Path

import serial

from capture import opened, send
from monitor import Timing, active
from separation import Separation
from wire import checked, decode, extract, require

SAVE = Path(".local/preferred-profile.json")
DEFAULT = [390, 6, 8, 9, 13, 9, 15]
MODES = ("usb", "ble", "compare")
POLICIES = ("all", "latest", "coalesced")


def allowed(values):
    if (
        not isinstance(values, list)
        or len(values) != 7
        or not all(type(x) == int for x in values)
    ):
        return False
    speed, ms, split, filtering, threshold, clear, palm = values
    return (
        speed in (100, 250, 390)
        and 5 <= ms <= 20
        and 0 <= split <= 12
        and filtering in (8, 9, 10, 11)
        and 8 <= threshold <= 32
        and clear == threshold - 4
        and 8 <= palm <= 64
    )


def favorite():
    try:
        values = json.loads(SAVE.read_text())
    except (ValueError, OSError):
        return None
    return values if allowed(values) else None


def emit(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


def start(port, profile, mode, policy):
    run = secrets.randbelow(0xFFFFFFFF) + 1
    token = secrets.token_bytes(16)
    request = struct.pack(
        "<I9B16s",
        run,
        mode,
        policy,
        [100, 250, 390].index(profile[0]),
        *profile[1:],
        token,
    )
    for _ in range(12):
        send(port, "start " + request.hex())
        reply = checked(port.read_until(b"\n", 128))
        if reply != ["ERR", "busy"]:
            break
        time.sleep(0.12)
    require(
        reply == ["READY", f"{run:08x}", bytes(profile[1:]).hex()],
        "Setup failed · " + " ".join(reply),
    )
    if mode:
        emit(radio=f"T4{run:08x}", key=base64.b64encode(token).decode())
    return run


def inputs(port):
    buf = bytearray()
    pipe = bytearray()
    ping = time.monotonic()
    while True:
        if time.monotonic() - ping > 0.35:
            send(port, "ping")
            ping = time.monotonic()
        ready, _, _ = select.select([port, sys.stdin], [], [], 0.05)
        if port in ready:
            raw = os.read(port.fileno(), 8192)
            ns = time.monotonic_ns()
            require(raw, "USB disconnected")
            buf.extend(raw)
            for packet in extract(buf):
                yield ("usb", ns, packet)
        if sys.stdin in ready:
            chunk = os.read(sys.stdin.fileno(), 65536)
            if not chunk:
                yield None
                return
            pipe.extend(chunk)
            while b"\n" in pipe:
                line, _, pipe = pipe.partition(b"\n")
                yield json.loads(line)
        yield "tick"


def session(port, profile, mode, policy):
    run = start(port, profile, mode, policy)
    target = f"T4{run:08x}"
    tracker = Timing(profile, MODES[mode], POLICIES[policy])
    sep = Separation()
    axes = False
    emit(
        bounds=[1024, 1024],
        max=4,
        profile=profile,
        favorite=favorite(),
        transport=MODES[mode],
    )
    last = 0
    saved = time.monotonic()
    path = Path(f"build/run-{run:08x}.json")

    def save():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(tracker.summary(), indent=2) + "\n")
        tmp.replace(path)

    try:
        for item in inputs(port):
            if item is None:
                return None
            if item == "tick":
                now = time.monotonic()
                if now - last > 0.1:
                    emit(stats=tracker.snapshot(time.monotonic_ns()))
                    last = now
                if now - saved > 2:
                    save()
                    saved = now
                continue
            if isinstance(item, list):
                if item in ([0], [1], [2]):
                    axes = item != [0]
                    if item == [2]:
                        sep = Separation()
                    else:
                        sep.reset()
                elif item == profile + [1]:
                    SAVE.write_text(json.dumps(profile) + "\n")
                    emit(saved=profile)
                elif allowed(item):
                    return item, mode, policy
                elif len(item) == 2 and item[0] in range(3) and item[1] in range(3):
                    return profile, *item
                elif item == [3]:
                    return profile, -1, policy
                continue
            if isinstance(item, dict):
                if item.get("target") != target:
                    continue
                if "link" in item:
                    emit(link=item["link"])
                    continue
                src, ns, packet = (
                    "ble",
                    item["ns"],
                    base64.b64decode(item["ble"], validate=True),
                )
            else:
                src, ns, packet = item
            try:
                row = decode(packet or b"", src, ns, run)
            except ValueError:
                tracker.totals[src + "_bad"] += 1
                continue
            if not tracker.add(row):
                continue
            if axes and src == tracker.source:
                sep.update(dict(row, points=active(row)))
                row["separation"] = sep.summary()
            emit(**row)
    finally:
        save()


def main():
    require(
        time.get_clock_info("monotonic").implementation == "mach_absolute_time()",
        "Expected Darwin absolute clock",
    )
    config = (favorite() or DEFAULT, -1, 0)
    notice = "Select a mode and press Start"
    while config:
        profile, mode, policy = config
        if mode < 0:
            emit(offline=notice)
            notice = "Select a mode and press Start"
            line = sys.stdin.buffer.readline()
            if not line:
                break
            item = json.loads(line)
            if (
                isinstance(item, list)
                and len(item) == 2
                and all(i in range(3) for i in item)
            ):
                config = (profile, *item)
            continue
        try:
            with opened() as port:
                port.timeout = 5
                try:
                    config = session(port, *config)
                finally:
                    with contextlib.suppress(OSError, serial.SerialException):
                        send(port, "stop")
                        time.sleep(0.12)
                    emit(radio="", key="")
        except (ValueError, OSError, serial.SerialException) as e:
            notice = str(e)
            config = (profile, -1, policy)


if __name__ == "__main__":
    main()
