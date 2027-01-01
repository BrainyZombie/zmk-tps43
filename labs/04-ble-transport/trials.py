"""Explicit USB-only bench trial. Never reset, flash, pair or start a radio."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from capture import opened, send
from live import DEFAULT, LP2, start
from monitor import Timing
from wire import SIZE, decode, require


def run(cadence, seconds):
    tracker = Timing(DEFAULT, "usb", "all")
    states = Counter()
    with opened() as port:
        try:
            runid = start(port, DEFAULT, 0, 0, cadence)
            print("Verified", cadence, LP2[cadence], flush=True)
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
                    row["cadence"] == cadence and row["lp2"] == LP2[cadence],
                    "Wrong cadence",
                )
                tracker.add(row)
                states[f"{row['mode']}/{row['cycle']}"] += 1
        finally:
            send(port, "stop")
            time.sleep(0.35)
    doc = tracker.summary()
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
        doc = run(1, opt.seconds)
        (opt.out / "restored.json").write_text(json.dumps(doc, indent=2) + "\n")
