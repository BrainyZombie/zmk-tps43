"""One CDC reader and one CoreBluetooth callback pipe. No rendering in the capture path."""

import base64
import contextlib
import json
import os
import select
import sys
import time
from enum import IntEnum
from pathlib import Path

import serial

from capture import opened, send
from monitor import Timing, active
from separation import Separation
from settings import DEFAULT_PROFILE, Profile, favorite
from stream import start
from wire import decode, extract, require

MODES = ("usb", "ble", "compare")
POLICIES = ("all", "latest", "coalesced", "adaptive")


HEARTBEAT_SECONDS = 0.35
DISPLAY_SECONDS = 0.1
SUMMARY_SECONDS = 2


class Control(IntEnum):
    END_AXES = 0
    START_AXES = 1
    RESET_AXES = 2
    STOP = 3
    PRESSURE = 4
    SAVE = 5


def emit(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


def wait_ready(port):
    # Setup may need several backoff intervals. Keep CDC alive while the pad
    # is absent, without hiding Stop behind a blocking serial read.
    while True:
        ready, _, _ = select.select([port, sys.stdin], [], [], HEARTBEAT_SECONDS)
        if port in ready:
            return
        if sys.stdin in ready:
            line = sys.stdin.buffer.readline()
            if not line or json.loads(line) == [Control.STOP]:
                raise ValueError("Sensor setup stopped")
        send(port, "ping")


def inputs(port):
    buf = bytearray()
    pipe = bytearray()
    ping = time.monotonic()
    while True:
        if time.monotonic() - ping > HEARTBEAT_SECONDS:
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


def session(port, profile: Profile, mode, policy):
    run, token = start(port, profile, mode, policy, wait_ready=wait_ready)
    target = f"T4{run:08x}"
    if mode:
        emit(radio=target, key=base64.b64encode(token).decode())
    tracker = Timing(profile.touch(), MODES[mode], POLICIES[policy])
    sep = Separation()
    axes = False
    emit(
        bounds=[1024, 1024],
        max=4,
        profile=profile.values(),
        transport=MODES[mode],
        policy=policy,
    )
    last = 0
    saved = time.monotonic()
    path = Path(f"build/run-{run:08x}.json")

    def save():
        tmp = path.with_suffix(".tmp")
        summary = tracker.summary()
        summary["idle_schedule"] = profile.idle_record()
        summary["firmware"] = port.lab_version
        tmp.write_text(json.dumps(summary, indent=2) + "\n")
        tmp.replace(path)

    try:
        for item in inputs(port):
            if item is None:
                return None
            if item == "tick":
                now = time.monotonic()
                if now - last > DISPLAY_SECONDS:
                    emit(stats=tracker.snapshot(time.monotonic_ns()))
                    last = now
                if now - saved > SUMMARY_SECONDS:
                    save()
                    saved = now
                continue
            if isinstance(item, list):
                if len(item) == 13:
                    return Profile.from_values(item), mode, policy
                if len(item) != 1:
                    continue
                action = item[0]
                if action == Control.STOP:
                    return profile, -1, policy
                if action == Control.SAVE:
                    profile.save()
                    emit(saved=profile.values())
                elif (
                    action == Control.PRESSURE
                    and POLICIES[policy] == "adaptive"
                    and mode
                ):
                    send(port, "pressure")
                    tracker.totals["manual_test"] += 1
                elif action == Control.RESET_AXES:
                    axes = True
                    sep = Separation()
                elif action in (Control.END_AXES, Control.START_AXES):
                    axes = action == Control.START_AXES
                    sep.reset()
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
    if (
        not isinstance(item, list)
        or len(item) != 15
        or not all(type(i) is int for i in item)
    ):
        return None
    if item[0] not in range(len(MODES)) or item[1] not in range(len(POLICIES)):
        return None
    try:
        return Profile.from_values(item[2:]), item[0], item[1]
    except ValueError:
        return None


def main():
    require(
        time.get_clock_info("monotonic").implementation == "mach_absolute_time()",
        "Expected Darwin absolute clock",
    )
    saved = favorite()
    profile = saved or DEFAULT_PROFILE
    emit(
        initial=profile.values(),
        defaults=DEFAULT_PROFILE.values(),
        favorite=saved.values() if saved else None,
    )
    config = (profile, -1, POLICIES.index("adaptive"))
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
            config = selection(item) or config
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
