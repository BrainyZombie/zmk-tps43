"""Read one verified USB CDC stream and pipe small JSON messages to the local viewer."""

import contextlib
import json
import os
import select
import sys
import time
from pathlib import Path

import serial

from analyze import ERRORS, checked, probe, require
from capture import ask, find
from monitor import Timing
from separation import Separation
from turbo import packets, settings


def decode(line):
    fields = checked(line)
    require(fields[0] == "L" and 7 <= len(fields) <= 12, "live packet")
    seq, stamp, cycle, mode, retry, err = map(int, fields[1:7])
    require(0 <= err < len(ERRORS) and retry in (0, 1), "bad flags")
    points = []
    for word in fields[7:]:
        slot, ident, phase, x, y, strength, area = map(int, word.split(","))
        require(0 <= slot < 5 and 0 <= phase <= 3 and not err, "bad contact")
        points.append([slot, ident, phase, x, y, strength, area])
    return {
        "seq": seq,
        "us": stamp,
        "cycle": cycle,
        "mode": mode,
        "retry": retry,
        "error": ERRORS[err] if err else None,
        "points": points,
    }


def apply(port, values):
    for attempt in range(4):
        try:
            result = settings(port, values)
            if result == settings(port):
                return result
        except ValueError:
            time.sleep(0.035)
    raise ValueError("Settings not verified. Check connection.")


def frames():
    with contextlib.redirect_stdout(sys.stderr):
        name = find()
    with serial.Serial(
        name, 115200, timeout=1, write_timeout=0.5, exclusive=True
    ) as port:
        time.sleep(0.18)
        require(
            checked(ask(port, "status")) == ["TPS43/6"], "Live firmware v6 required"
        )
        for _ in range(4):
            cfg = probe(checked(ask(port, "probe")))
            if (
                not cfg["rc"]
                and cfg["xy_limits"] == [1024, 1024]
                and cfg["max_contacts"] == 4
                and cfg["config"] in ("6c06", "6c07")
            ):
                break
        else:
            raise ValueError("Check sensor setup")
        if cfg["event_mode"]:
            probe(checked(ask(port, "stream")))
        if cfg["default_read"] == "000d":
            probe(checked(ask(port, "pointer-zero")))
        while True:
            speed = profile[0]
            apply(port, profile[1:])
            yield {
                "bounds": cfg["xy_limits"],
                "max": cfg["max_contacts"],
                "profile": profile.copy(),
                "favorite": favorite(),
            }
            tracker = Timing(profile.copy())
            separation = Separation()
            testing = False
            stream = packets(port, speed, False)
            try:
                for row in stream:
                    if testing:
                        separation.update(row)
                        if row["seq"] % 6 == 0:
                            row["separation"] = separation.summary()
                    tracker.add(row)
                    yield row
                    if controls and select.select([sys.stdin], [], [], 0)[0]:
                        line = sys.stdin.readline()
                        if not line:
                            return
                        new = json.loads(line)
                        if new in ([0], [1], [2]):
                            testing = new != [0]
                            if new == [2]:
                                separation = Separation()
                            else:
                                separation.reset()
                            tracker.axes = separation
                            continue
                        if new == profile + [1]:
                            SAVE.write_text(json.dumps(profile) + "\n")
                            yield {"saved": profile.copy()}
                            continue
                        if not allowed(new):
                            continue
                        profile[:] = new
                        break
            finally:
                stream.close()
                tracker.save()


SAVE = Path(".local/preferred-profile.json")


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


controls = os.getenv("TPS43_CONTROLS") == "1"
profile = favorite() or [390, 6, 6, 9, 16, 12, 25]


def main():
    while True:
        try:
            for item in frames():
                print(json.dumps(item, separators=(",", ":")), flush=True)
            return
        except (ValueError, serial.SerialException) as e:
            if isinstance(e, ValueError) and str(e) in (
                "Live stream interrupted",
                "Settings not verified. Check connection.",
            ):
                profile[:] = [100, 13, 3, 11, 16, 12, 25]
            print(json.dumps({"offline": str(e)}), flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
