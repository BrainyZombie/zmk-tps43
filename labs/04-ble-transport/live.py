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
POLICIES = ("all", "latest", "coalesced", "adaptive")
# Follow flag, three periods (ms), two dwell times (seconds).
IDLE_DEFAULT = [1, 50, 80, 250, 10, 20]


def valid_idle(v):
    return (
        isinstance(v, list)
        and len(v) == 6
        and all(type(i) is int for i in v)
        and v[0] in (0, 1)
        and all(10 <= ms <= 250 and ms % 5 == 0 for ms in v[1:4])
        and 1 <= v[4] <= 240
        and 20 <= v[5] <= 1200
        and v[5] % 20 == 0
    )


def idle_bytes(v):
    require(valid_idle(v), "Invalid idle schedule")
    return bytes([*v[1:5], v[5] // 20])


def valid_profile(v):
    return isinstance(v, list) and allowed(v[:7]) and valid_idle(v[7:])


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
    if allowed(values):
        return values + IDLE_DEFAULT
    return values if valid_profile(values) else None


def emit(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


def start(port, profile, mode, policy, idle=IDLE_DEFAULT):
    require(allowed(profile), "Invalid touch settings")
    encoded = idle_bytes(idle)
    run = secrets.randbelow(0xFFFFFFFF) + 1
    token = secrets.token_bytes(16)
    request = struct.pack(
        "<I10B5s16s",
        run,
        mode,
        policy,
        [100, 250, 390].index(profile[0]),
        idle[0],
        *profile[1:],
        encoded,
        token,
    )
    for _ in range(12):
        send(port, "start " + request.hex())
        reply = checked(port.read_until(b"\n", 128))
        if reply != ["ERR", "busy"]:
            break
        time.sleep(0.12)
    require(
        reply
        == [
            "READY",
            f"{run:08x}",
            bytes(profile[1:]).hex(),
            str(idle[0]),
            encoded.hex(),
        ],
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


def session(port, settings, mode, policy):
    profile, idle = settings[:7], settings[7:]
    run = start(port, profile, mode, policy, idle)
    target = f"T4{run:08x}"
    tracker = Timing(profile, MODES[mode], POLICIES[policy])
    sep = Separation()
    axes = False
    emit(
        bounds=[1024, 1024],
        max=4,
        profile=settings,
        favorite=favorite(),
        transport=MODES[mode],
        policy=policy,
    )
    last = 0
    saved = time.monotonic()
    path = Path(f"build/run-{run:08x}.json")

    def save():
        tmp = path.with_suffix(".tmp")
        summary = tracker.summary()
        summary["idle_schedule"] = dict(
            zip(
                ("follow", "idle_ms", "lp1_ms", "lp2_ms", "idle_s", "lp1_s"),
                idle,
                strict=True,
            )
        )
        tmp.write_text(json.dumps(summary, indent=2) + "\n")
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
                elif item == [5]:
                    SAVE.write_text(json.dumps(settings) + "\n")
                    emit(saved=settings)
                elif item == [4] and policy == 3 and mode:
                    send(port, "pressure")
                    tracker.totals["manual_test"] += 1
                elif valid_profile(item):
                    return item, mode, policy
                elif item == [3]:
                    return settings, -1, policy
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
            if tracker.pressure:
                send(port, "pressure")
                tracker.pressure = False
            if axes and src == tracker.source:
                sep.update(dict(row, points=active(row)))
                row["separation"] = sep.summary()
            emit(**row)
    finally:
        save()


def selection(item):
    return (
        isinstance(item, list)
        and len(item) == 15
        and valid_profile(item[2:])
        and item[0] in range(3)
        and item[1] in range(4)
    )


def main():
    require(
        time.get_clock_info("monotonic").implementation == "mach_absolute_time()",
        "Expected Darwin absolute clock",
    )
    saved = favorite()
    settings = saved or DEFAULT + IDLE_DEFAULT
    emit(initial=settings, favorite=saved)
    config = (settings, -1, 3)
    notice = "Select a mode and press Start"
    while config:
        settings, mode, policy = config
        if mode < 0:
            emit(offline=notice)
            notice = "Select a mode and press Start"
            line = sys.stdin.buffer.readline()
            if not line:
                break
            item = json.loads(line)
            if selection(item):
                config = (item[2:], item[0], item[1])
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
            config = (settings, -1, policy)


if __name__ == "__main__":
    main()
