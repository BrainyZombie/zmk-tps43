"""Bounded, aggregate-only timing for the fast viewer. Never store positions."""

import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


class Timing:
    def __init__(self, profile):
        self.profile = profile
        self.prev = None
        self.rows = defaultdict(list)
        self.totals = Counter()
        self.last = time.monotonic()
        self.mindist = None

    def add(self, r):
        p = self.prev
        self.prev = r
        self.totals["samples"] += 1
        self.totals["gaps"] += r["lost"]
        self.totals["invalid"] += bool(r["error"])
        self.totals["retries"] += r["retry"]
        n = len(r["points"])
        if n and r["mode"] == 0 and not r["error"]:
            self.totals["touch"] += 1
            self.totals["touch_retries"] += r["retry"]
            if (
                p
                and p["mode"] == 0
                and len(p["points"]) == n
                and not p["error"]
                and not r["lost"]
            ):
                dt = (r["us"] - p["us"]) & 0xFFFFFFFF
                span = self.rows[n]
                if len(span) >= 8000:
                    del span[:1000]
                span.append(
                    (dt, r["cycle"], r["missed"], any(q[2] == 1 for q in r["points"]))
                )
                if n == 2:
                    a, b = r["points"]
                    d = math.hypot(43 * (a[3] - b[3]), 40 * (a[4] - b[4])) / 1024
                    self.mindist = round(min(self.mindist or 99, d), 2)
        if time.monotonic() - self.last >= 2:
            self.save()

    def save(self):
        data = {
            "profile": self.profile,
            "totals": dict(self.totals),
            "active": {},
            "min_pair_estimate_mm": self.mindist,
        }
        for k, span in self.rows.items():
            dt, cycle, miss, moving = zip(*span)
            data["active"][k] = {
                "n": len(dt),
                "read_hz": round(1e6 * len(dt) / sum(dt), 1),
                "median_us": median(dt),
                "p95_us": sorted(dt)[math.ceil(0.95 * len(dt)) - 1],
                "cycle_ms": median(cycle),
                "cycle_mean_hz": round(1000 * len(cycle) / sum(cycle), 1)
                if sum(cycle)
                else None,
                "missed": sum(miss),
                "moving": sum(moving),
            }
        if hasattr(self, "axes"):
            data["separation"] = self.axes.summary()
        tmp = Path("build/fast-stats.tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n")
        tmp.replace("build/fast-stats.json")
        self.last = time.monotonic()
