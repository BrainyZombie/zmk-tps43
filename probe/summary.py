"""Summarize locally delivered AppKit events. No global input access."""

import collections
import sys
from pathlib import Path


def summarize(lines):
    counts = collections.Counter()
    movement = {}
    totals = collections.defaultdict(float)
    reveal = {}
    change = 0
    for line in lines:
        stamp, window, kind, *fields = line.split()
        stamp = float(stamp)
        counts[kind] += 1
        if kind == "pointer":
            movement[window] = fields
        if kind in ("scroll", "magnify", "rotate"):
            delta = float(fields[0])
            if kind == "scroll":
                if fields[3] != "1" or fields[2] != "0":
                    continue
                counts["precise non-momentum"] += 1
            totals[kind + (" positive" if delta > 0 else " negative")] += delta
        if kind == "active-space-changed":
            change += 1
        if kind == "state":
            state = dict(field.split("=") for field in fields)
            if state["active"] == "0" and state["visible"] == "1":
                reveal.setdefault(window, (stamp, change))
            elif window in reveal:
                start, prior = reveal.pop(window)
                if state["active"] == "0" and prior == change:
                    print(
                        "Inactive neighbor visible then hidden without a Space change, seconds",
                        round(stamp - start, 3),
                    )
    print("Events", dict(counts))
    print(
        "Signed totals excluding momentum", {k: round(v, 3) for k, v in totals.items()}
    )
    print("Pointer event count and net delta per window", movement)


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("build/events.log")
    summarize(path.read_text().splitlines())
