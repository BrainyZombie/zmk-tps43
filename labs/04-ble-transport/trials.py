"""Explicit USB-only bench trial. Never reset, flash, pair or start a radio."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from capture import opened, send
from monitor import Timing
from settings import DEFAULT_PROFILE, Profile
from stream import start
from wire import SIZE, decode, require

SCHEDULES = [
    [0, 50, 80, 160, 10, 20],
    [1, 50, 80, 160, 10, 20],
    [1, 50, 80, 150, 10, 20],
    DEFAULT_PROFILE.idle(),
]


def run(cadence, seconds):
    schedule = SCHEDULES[cadence]
    profile = Profile.from_values(DEFAULT_PROFILE.touch() + schedule)
    tracker = Timing(profile.touch(), "usb", "all")
    states = Counter()
    with opened() as port:
        try:
            runid, _ = start(port, profile, 0, 0)
            print("Verified", cadence, schedule[3], flush=True)
            began = ping = time.monotonic()
            while time.monotonic() - began < seconds:
                if time.monotonic() - ping > 0.25:
                    send(port, "ping")
                    ping = time.monotonic()
                data = port.read(SIZE)
                stamp = time.monotonic_ns()
                require(len(data) == SIZE, "Incomplete frame or sensor halted")
                row = decode(data, "usb", stamp, runid)
                require(
                    row["cadence"] == schedule[0] and row["lp2"] == schedule[3],
                    "Wrong cadence",
                )
                tracker.add(row)
                states[f"{row['mode']}/{row['cycle']}"] += 1
        finally:
            send(port, "stop")
            time.sleep(0.35)
    doc = tracker.summary()
    doc["idle_schedule"] = profile.idle_record()
    doc["mode_rawCycle_counts"] = dict(states)
    print(
        "Samples",
        doc["totals"],
        states.most_common(5),
        doc["distributions"].get("mode_4_interval_ms"),
        flush=True,
    )
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seconds", type=int, default=8)
    opt = parser.parse_args()
    opt.out.mkdir(exist_ok=False, parents=True)
    try:
        for cadence in [0, 1, 2, 3]:
            doc = run(cadence, opt.seconds)
            (opt.out / f"poll-{cadence}.json").write_text(
                json.dumps(doc, indent=2) + "\n"
            )
    finally:
        doc = run(3, opt.seconds)
        (opt.out / "restored.json").write_text(json.dumps(doc, indent=2) + "\n")
