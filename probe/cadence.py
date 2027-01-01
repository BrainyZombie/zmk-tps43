"""Measure delivered TPS43 contact timing without assuming synchronized clocks."""

import math
import statistics
import sys
from itertools import pairwise
from pathlib import Path


def quantile(values, fraction):
    return sorted(values)[math.ceil(len(values) * fraction) - 1]


def analyze(lines):
    rows = []
    for line in lines:
        if line.startswith("#"):
            continue
        host, pad, seq, device, n, _, *points = line.split()
        if pad != "TPS43":
            continue
        assert len(points) == int(n)
        count = sum(p.split("/")[1] in ("3", "4") for p in points)
        rows.append(
            (round(float(host) * 1e6), int(seq), round(float(device) * 1000), count)
        )
    assert len(rows) > 1
    pairs = list(pairwise(rows))
    host_gaps = [(b[0] - a[0]) / 1000 for a, b in pairs]
    device_gaps = [b[2] - a[2] for a, b in pairs]
    assert min(host_gaps) >= 0 and min(device_gaps) >= 0, (
        "Expected one unwrapped session"
    )
    print(
        f"{len(rows)} callbacks, {sum(host_gaps) / 1000:.3f} s host, {sum(device_gaps) / 1000:.3f} s device"
    )
    print("Callback sequence discontinuities", sum(b[1] != a[1] + 1 for a, b in pairs))
    for count in [None, 1, 2]:
        idx = [
            i
            for i, (a, b) in enumerate(pairs)
            if count is None or a[3] == b[3] == count
        ]
        if not idx:
            continue
        for name, gaps in [("device", device_gaps), ("host", host_gaps)]:
            selected = [gaps[i] for i in idx]
            hz = 1000 / statistics.mean(selected)
            print(
                f"{count or 'all'} {name}: {len(idx)} intervals, {hz:.2f} Hz, median {statistics.median(selected):.3f} ms, p95 {quantile(selected, 0.95):.3f} ms, max {max(selected):.3f} ms"
            )
    groups = [rows[0][0]]
    for gap, r in zip(host_gaps, rows[1:], strict=True):
        if gap >= 3:
            groups.append(r[0])
    print(
        f"Arrivals grouped at gaps under 3 ms: {len(groups)} groups, {(len(groups) - 1) * 1e6 / (groups[-1] - groups[0]):.2f} groups/s"
    )
    print(
        "Gaps under 1 ms",
        sum(g < 1 for g in host_gaps),
        "over 25 ms",
        sum(g > 25 for g in host_gaps),
    )
    # Relative delay only. Includes host scheduling, clock drift and timestamp quantization.
    offset = [(h - rows[0][0]) / 1000 - (d - rows[0][2]) for h, _, d, _ in rows]
    best = min(offset)
    print(
        f"Delay relative to best observed sample: median {statistics.median(offset) - best:.2f} ms, p95 {quantile(offset, 0.95) - best:.2f} ms, max {max(offset) - best:.2f} ms"
    )


if __name__ == "__main__":
    analyze(Path(sys.argv[1]).read_text().splitlines())
