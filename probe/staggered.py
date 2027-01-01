"""Compare foreground AppKit activity with continuous two-contact intervals on CDC."""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from control import exchange, opened


def capture(seconds, path):
    with opened() as (port, _), path.open("x") as out:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            line = exchange(port, "status")
            print(f"{time.monotonic():.5f}", line, file=out, flush=True)
            time.sleep(0.018)


def windows(rows):
    prev = None
    window = []
    for row in rows:
        stamp, *fields = row.split()
        d = {k: int(v) for k, v in (f.split("=") for f in fields)}
        d["t"] = float(stamp)
        if prev and (
            d["t"] - prev["t"] > 0.10
            or any(
                d[x] != prev[x]
                for x in ("contacts", "down", "lift", "sync", "resets", "armed")
            )
        ):
            yield window
            window = []
        window.append(d)
        prev = d
    if window:
        yield window


def analyze(rows, events):
    previous = []
    for win in windows(rows):
        first, last = win[0], win[-1]
        prior = previous
        previous = win
        start, end = first["t"], last["t"]
        if first["contacts"] != 2 or not first["sync"] or end - start < 0.18:
            continue
        if not prior or start - prior[-1]["t"] > 0.10:
            continue
        if last["sent"] <= first["sent"]:
            continue
        host = [e for e in events if start + 0.08 <= float(e[0]) <= end]
        scroll = [
            e
            for e in host
            if e[2] == "scroll" and float(e[3]) and e[5] == "0" and e[6] == "1"
        ]
        pointers = [e for e in host if e[2] == "pointer" and float(e[0]) > start + 0.25]
        prior_states = [e for e in events if e[2] == "state" and float(e[0]) <= start]
        if not prior_states:
            continue
        views = {e[1]: e for e in prior_states}
        state = next(
            (e for e in views.values() if "key=1" in e and "active=1" in e), []
        )

        if not all(x in state for x in ("key=1", "active=1", "inside=1")) or any(
            e[2] == "state" and start <= float(e[0]) <= end for e in events
        ):
            continue
        print(
            f"{start:.2f} prior={prior[-1]['contacts']} prior_s={prior[-1]['t'] - prior[0]['t']:.2f} pair_s={end - start:.2f} pointer_samples={len(pointers)} scroll_events={len(scroll)} magnify_events={sum(e[2] == 'magnify' for e in host)} dropped={last['dropped'] - first['dropped']}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--seconds", type=int, choices=range(1, 121), metavar="1..120")
    args = parser.parse_args()
    if args.seconds:
        capture(args.seconds, args.log)
    analyze(
        args.log.read_text().splitlines(),
        [l.split() for l in Path("build/events.log").read_text().splitlines()],
    )
