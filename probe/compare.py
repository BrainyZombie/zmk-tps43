"""Compare transitions in local MultitouchSupport callbacks with AppKit events."""

import itertools
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Frame:
    t: float
    seq: int
    distance: float
    points: dict

    @property
    def active(self):
        return {i for i, (state, *_) in self.points.items() if state in (3, 4)}


def load(path):
    devices = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        now, name, seq, _stamp, count, dist, *points = line.split()
        contacts = {}
        for p in points:
            ident, state, kind, hand, size, _major, _minor = p.split("/")
            contacts[int(ident)] = (int(state), int(kind), int(hand), float(size))
        assert len(contacts) == int(count)
        devices.setdefault(name, []).append(
            Frame(float(now), int(seq), float(dist), contacts)
        )
    return devices


def analyze(rows, events):
    # Find sustained pairs independently of the previous contact count. An
    # intervening empty callback or replacement therefore remains observable.
    i = 0
    while i < len(rows):
        entry = rows[i]
        pair = entry.active
        i += 1
        if len(pair) != 2:
            continue
        begin = i - 1
        while i < len(rows) and rows[i].active == pair:
            i += 1
        end = rows[i - 1]
        if end.t - entry.t < 0.18:
            continue
        pre = [r for r in rows[:begin] if 0 <= entry.t - r.t <= 0.15]
        single = next((r for r in pre if len(r.active) == 1), None)
        if single is None:
            continue
        anchor = next(iter(single.active))
        band = [r for r in pre if r.t >= single.t] + rows[begin:i]
        join = [r for r in band if r.t <= entry.t + 0.04]
        newcomer = next(iter(pair - {anchor})) if anchor in pair else None
        trace = []
        for r in join:
            if newcomer in r.points:
                v = r.points[newcomer][0]
                if not trace or trace[-1] != v:
                    trace.append(v)
        d = [r.distance for r in rows[begin:i] if r.distance > 0]
        h = [e for e in events if entry.t <= float(e[0]) <= end.t]
        scroll = [
            e
            for e in h
            if e[2] == "scroll" and e[5] == "0" and e[6] == "1" and float(e[3]) != 0
        ]
        pointer = [e for e in h if e[2] == "pointer" and float(e[0]) > entry.t + 0.25]
        both = [r for r in rows[begin:i] if r.t - entry.t >= 0.15]
        types = {
            tuple(r.points[f][1] for f in (anchor, newcomer))
            for r in both
            if newcomer is not None
        }
        labels = ",".join(f"{a}/{b}" for a, b in sorted(types))
        size = entry.points[newcomer][3] if newcomer is not None else None
        print(
            f"pair_frame={entry.seq} duration_ms={round(1000 * (end.t - entry.t))}",
            f"seq_gaps={sum(b.seq != a.seq + 1 for a, b in itertools.pairwise(band))}",
            f"blank={sum(not r.points for r in band)} inactive={sum(not r.active for r in band)}",
            f"original_active={all(anchor in r.active for r in band)}",
            "new_states=" + "->".join(map(str, trace)),
            f"spacing_mm={statistics.median(d):.1f}" if d else "spacing_mm=unknown",
            f"first/new_types={labels} new_size_at_start={size}",
            f"scroll={len(scroll)} pointer_samples={len(pointer)}",
        )


if __name__ == "__main__":
    events = [line.split() for line in Path(sys.argv[2]).read_text().splitlines()]
    for name, rows in load(Path(sys.argv[1])).items():
        print(name)
        analyze(rows, events)
