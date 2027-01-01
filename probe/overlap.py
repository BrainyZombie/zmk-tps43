"""Summarize focused AppKit activity only inside the same eight-second interiors."""

import sys
from collections import Counter
from pathlib import Path


def report(directory):
    events = [
        row.split() for row in (directory / "events.log").read_text().splitlines()
    ]
    for row in (directory / "windows.log").read_text().splitlines():
        iteration, n, t, _ = row.split()
        a = float(t) + 0.5
        selected = [e for e in events if a <= float(e[0]) < a + 8]
        kinds = Counter(e[2] for e in selected)
        scroll = [
            float(e[0])
            for e in selected
            if e[2] == "scroll" and float(e[3]) and e[5] == "0" and e[6] == "1"
        ]
        keys = [float(e[0]) for e in selected if e[2] == "key-down"]
        during = sum(scroll[0] < k < scroll[-1] for k in keys) if scroll else 0
        print(
            f"round={iteration} fingers={n} pointer_samples={kinds['pointer']} moving_scroll={len(scroll)} key_down={len(keys)} key_up={kinds['key-up']} downs_between_scroll_events={during}"
        )


if __name__ == "__main__":
    report(Path(sys.argv[1]))
