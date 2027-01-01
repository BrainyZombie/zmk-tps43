"""Count native transitions and focused AppKit events inside a captured trial."""

import sys
from collections import Counter
from pathlib import Path

from compare import load
from staggered import analyze


def report(directory):
    rows = load(directory / "contacts.log")["TPS43"]
    cdc = (directory / "status.log").read_text().splitlines()
    events = [
        line.split() for line in (directory / "events.log").read_text().splitlines()
    ]
    start = float(cdc[0].split()[0])
    end = float(cdc[-1].split()[0])
    selected = [e for e in events if start <= float(e[0]) <= end]
    print("Focused events", dict(Counter(e[2] for e in selected)))
    print(
        "Magnify",
        dict(
            Counter(
                "in" if float(e[3]) > 0 else "out"
                for e in selected
                if e[2] == "magnify" and float(e[3])
            )
        ),
    )
    print("Maximum active contacts", max(len(row.active) for row in rows))
    prev = set()
    downs = Counter()
    lifts = Counter()
    for row in rows:
        if row.active - prev:
            downs[len(row.active - prev)] += 1
        if prev - row.active:
            lifts[len(prev - row.active)] += 1
        prev = row.active
    print("New contacts per callback", dict(downs), "departures", dict(lifts))
    prev = set()
    began = None
    for row in rows:
        if not prev and len(row.active) == 1:
            began = row.t
        if len(row.active) > 1:
            began = None
        if began and not row.active:
            if row.t - began <= 0.2:
                clicks = Counter(
                    e[2] for e in selected if began <= float(e[0]) <= row.t + 0.35
                )
                print(
                    "Short single contact, host ms",
                    round((row.t - began) * 1000),
                    "click down/up",
                    clicks["click-down"],
                    clicks["click-up"],
                )
            began = None
        prev = row.active
    analyze(cdc, events)


if __name__ == "__main__":
    report(Path(sys.argv[1]))
