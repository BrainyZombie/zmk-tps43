"""Summarize matched, uninterrupted active windows from host_trial.py."""

import sys
from itertools import groupby, pairwise
from pathlib import Path
from statistics import median

from cadence import quantile


def summarize(lines, start, count, duration=8):
    # Discard both boundaries of the nine-second prompt. Never splice across lifts.
    rows = []
    identity = None
    for line in lines:
        if line.startswith("#"):
            continue
        host, pad, seq, device, n, _, *points = line.split()
        if pad != "TPS43" or not start + 0.5 <= float(host) < start + 0.5 + duration:
            continue
        ids = {p.split("/")[0] for p in points if p.split("/")[1] in ("3", "4")}
        if identity is None:
            identity = ids
        if ids != identity or len(ids) != count or int(n) != count:
            raise ValueError("contact count or identity changed")
        rows.append((round(float(host) * 1e6), int(seq), round(float(device) * 1000)))
    if len(rows) < 2:
        raise ValueError("no sustained callbacks")
    gaps = [(b[0] - a[0]) / 1000 for a, b in pairwise(rows)]
    span = (rows[-1][0] - rows[0][0]) / 1e6
    if min(gaps) < 0 or span < duration - 0.1:
        raise ValueError("short or unordered trace")
    ticks = [(b[2] - a[2]) % (1 << 21) for a, b in pairwise(rows)]
    if not sum(ticks) or max(ticks) > 8000:
        raise ValueError("invalid device time")
    groups = [rows[0][0]] + [
        r[0] for g, r in zip(gaps, rows[1:], strict=True) if g >= 3
    ]
    split = sum(b[1] != a[1] + 1 for a, b in pairwise(rows))
    if len(groups) < 2:
        raise ValueError("fewer than two groups")
    return (
        f"n={len(rows)} seq_gaps={split} host_hz={len(gaps) / span:.2f} "
        f"device_hz={1000 * len(gaps) / sum(ticks):.2f} "
        f"groups_hz={(len(groups) - 1) * 1e6 / (groups[-1] - groups[0]):.2f} "
        f"median_ms={median(gaps):.3f} p95_ms={quantile(gaps, 0.95):.3f} "
        f"p99_ms={quantile(gaps, 0.99):.3f} max_ms={max(gaps):.3f} "
        f"gt25ms={sum(g > 25 for g in gaps)} gt40ms={sum(g > 40 for g in gaps)}"
    )


def analyze(directory):
    lines = (directory / "contacts.log").read_text().splitlines()
    trials = (directory / "windows.log").read_text().splitlines()
    if len(trials) != 4:
        print("Incomplete trial", len(trials), "of 4 windows")
    for trial in trials:
        repeat, count, start, end = trial.split()
        try:
            if float(end) - float(start) < 9:
                raise ValueError("prompt ended early")
            result = summarize(lines, float(start), int(count))
        except ValueError as e:
            result = f"excluded ({e})"
        print(f"round={repeat} fingers={count}", result)


def historical(path):
    """Use every continuous 1/2-finger run of at least 700 ms in a prior trace."""
    from compare import load

    lines = path.read_text().splitlines()
    for ids, group in groupby(load(path)["TPS43"], key=lambda r: r.active):
        rows = list(group)
        if len(ids) not in (1, 2) or rows[-1].t - rows[0].t < 0.7:
            continue
        # Equal 600 ms interiors avoid reporting pauses and lift tails as latency.
        start = (rows[0].t + rows[-1].t) / 2 - 0.8
        print(
            f"first_seq={rows[0].seq} fingers={len(ids)}",
            summarize(lines, start, len(ids), 0.6),
        )


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.is_file():
        historical(path)
    else:
        analyze(path)
