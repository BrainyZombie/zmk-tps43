"""Compare focused test keys with adjacent native contacts and nearby AppKit scrolling."""

import sys
from bisect import bisect_left
from collections import Counter
from pathlib import Path

from compare import load


def report(directory):
    rows = load(directory / "contacts.log")["TPS43"]
    times = [x.t for x in rows]
    status = (directory / "status.log").read_text().splitlines()
    a, b = (float(status[i].split()[0]) for i in (0, -1))
    events = [
        line.split()
        for line in (directory / "events.log").read_text().splitlines()
        if a <= float(line.split()[0]) <= b
    ]
    scroll = [
        float(e[0])
        for e in events
        if e[2] == "scroll" and float(e[3]) and e[5] == "0" and e[6] == "1"
    ]
    all_keys, paired, moving = Counter(), Counter(), Counter()
    for e in events:
        if e[2] not in ("key-down", "key-up") or e[3] not in ("A", "J"):
            continue
        key = e[3], e[2]
        all_keys[key] += 1
        t = float(e[0])
        i = bisect_left(times, t)
        if not (
            0 < i < len(rows)
            and len(rows[i - 1].active) == 2
            and rows[i - 1].active == rows[i].active
        ):
            continue
        paired[key] += 1
        j = bisect_left(scroll, t)
        if 0 < j < len(scroll) and max(t - scroll[j - 1], scroll[j] - t) < 0.100:
            moving[key] += 1
    print("All focused test keys", dict(all_keys))
    print("Stable pair in adjacent native callbacks", dict(paired))
    print("Also moving scroll within 100 ms on each side", dict(moving))
    print("Precise nonzero non-momentum scroll events", len(scroll))


if __name__ == "__main__":
    report(Path(sys.argv[1]))
