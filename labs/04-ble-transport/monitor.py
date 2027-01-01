"""Pre-render timing. Keep positions in memory only for the two current frames."""

import math
from collections import Counter, defaultdict, deque
from statistics import median, pstdev

# Host timing policy. The firmware has its own independent backlog checks.
HISTORY_LIMIT = 8000
WINDOW_NS = 2_000_000_000
PRESSURE_SAMPLES = 3
PRESSURE_WINDOW_NS = 500_000_000
PRESSURE_COOLDOWN_NS = 350_000_000
PRESSURE_FLOOR_MS = 35


def stats(xs):
    if not xs:
        return {}
    a = sorted(xs)
    return {
        "n": len(a),
        "median": round(median(a), 3),
        "p95": round(a[math.ceil(0.95 * len(a)) - 1], 3),
        "sd": round(pstdev(a), 3),
        "maximum": round(a[-1], 3),
    }


def active(r):
    return [p for p in r["points"] if p[2] < 3]


def elapsed(end, start):
    return ((end - start) & 0xFFFFFFFF) / 1000


class Timing:
    def __init__(self, profile, mode, policy):
        self.profile, self.mode, self.policy = profile, mode, policy
        self.prev = {}
        self.totals = Counter()
        self.recent = defaultdict(lambda: deque(maxlen=1000))
        self.spans = defaultdict(lambda: deque(maxlen=HISTORY_LIMIT))
        self.unmatched = {}
        self.pending = {}
        self.last_pair = None
        self.pressure = False
        self.slow = deque(maxlen=PRESSURE_SAMPLES)
        self.next_signal = 0
        self.poll = {}
        self.reasons = Counter()
        self.match_by_count = defaultdict(lambda: deque(maxlen=HISTORY_LIMIT))
        self.links = Counter()
        self.last_done = None
        self.link = {}
        self.source = "ble" if mode == "ble" else "usb"

    def measure(self, key, ns, value):
        self.recent[key].append((ns, value))
        self.spans[key].append(value)

    def observe_delay(self, ns, ms):
        # Ignore isolated OS scheduling hiccups. These are receiver-side
        # symptoms, not evidence of RF interference.
        if (
            self.policy != "adaptive"
            or ns < self.next_signal
            or ms <= max(PRESSURE_FLOOR_MS, 2 * self.link.get("interval_ms", 15))
        ):
            return
        self.slow.append(ns)
        if (
            len(self.slow) == PRESSURE_SAMPLES
            and ns - self.slow[0] <= PRESSURE_WINDOW_NS
        ):
            self.pressure = True
            self.totals["host_pressure"] += 1
            self.next_signal = ns + PRESSURE_COOLDOWN_NS
            self.slow.clear()

    def pair(self, r):
        other = self.unmatched.pop(r["seq"], None)
        if other is None:
            self.unmatched[r["seq"]] = r["source"], r["ns"], r["us"]
            if len(self.unmatched) > 1024:
                self.unmatched.pop(next(iter(self.unmatched)))
            return
        src, ns, us = other
        if us != r["us"] or src == r["source"]:
            self.totals["mismatch"] += 1
            return
        delta = (r["ns"] - ns) * (1 if src == "usb" else -1) / 1e6
        self.measure("ble_minus_usb_ms", max(ns, r["ns"]), delta)
        self.observe_delay(max(ns, r["ns"]), delta)
        if not r["error"] and r["mode"] == 0 and active(r):
            self.match_by_count[len(active(r))].append(delta)
        self.last_pair = r["seq"]
        self.totals["matched"] += 1

    def add(self, r):
        src, ns = r["source"], r["ns"]
        p = self.prev.get(src)
        c = self.totals
        if p and r["seq"] <= p["seq"]:
            c[src + "_duplicate_or_late"] += 1
            return False
        if src == "ble" and (not p or r["epoch"] != p["epoch"]):
            c["epochs"] += 1
            c["sync"] += int(r["sync"])
            c["missing_sync"] += int(not r["sync"])
            self.pending.clear()
            self.slow.clear()
            self.last_done = None
            p = None
        self.prev[src] = r
        c[src] += 1
        key = "serial" if src == "ble" else "seq"
        r["lost"] = max(0, r[key] - (p[key] if p else 0) - 1)
        c[src + "_lost"] += r["lost"]
        if p:
            self.measure(src + "_interval_ms", ns, (ns - p["ns"]) / 1e6)
        if src == "ble":
            self._record_delivery(r, p)
        if self.mode == "compare":
            self.pair(r)
        if src == self.source:
            self._record_acquisition(r, p)
        if r.get("cancelled"):
            c[src + "_cancel"] += len(r["points"])
        if not r["error"]:
            for point in r["points"]:
                if point[2] in (0, 3):
                    c[src + ("_down" if point[2] == 0 else "_lift")] += 1
                    if point[2] == 3 and active(r):
                        c[src + "_partial"] += 1
        return True

    def _record_delivery(self, r, p):
        ns, c = r["ns"], self.totals
        if self.mode == "ble" and p:
            self.observe_delay(ns, (ns - p["ns"]) / 1e6 - (r["us"] - p["us"]) / 1000)
        for k in ("replaced", "overflow", "rejected", "expired", "switches"):
            c[k] = r[k]
        reason = ("All", "Queue", "Mac delay", "TX busy")[r["reason"]]
        self.reasons[reason] += 1
        self.link = {
            "reason": reason,
            "interval_ms": r["interval"] * 1.25,
            "mtu": r["mtu"],
            "depth": r["depth"],
            "epoch": r["epoch"],
        }
        self.links[f"{r['interval'] * 1.25}ms/{r['mtu']}"] += 1
        if (
            p
            and r["mode"] == 0
            and p["mode"] == 0
            and not (r["error"] or p["error"])
            and active(r)
            and len(active(r)) == len(active(p))
        ):
            self.spans[f"ble_{len(active(r))}_interval_ms"].append((ns - p["ns"]) / 1e6)
        self.measure("depth", ns, r["depth"])
        self.measure("read_to_enqueue_ms", ns, elapsed(r["enqueue"], r["us"]))
        self.measure("queue_ms", ns, elapsed(r["submit"], r["enqueue"]))
        self.pending[r["seq"]] = r["submit"]
        if len(self.pending) > 256:
            self.pending.pop(next(iter(self.pending)))
        done = r["doneSeq"]
        if done in self.pending and done != self.last_done:
            self.measure(
                "submit_to_callback_ms",
                ns,
                elapsed(r["done"], self.pending.pop(done)),
            )
            self.last_done = done
        if (
            p
            and r["seq"] - p["seq"]
            != r["serial"]
            - p["serial"]
            + r["replaced"]
            - p["replaced"]
            + r["expired"]
            - p["expired"]
        ):
            c["unexplained_gap_events"] += 1

    def _record_acquisition(self, r, p):
        ns, c = r["ns"], self.totals
        self.poll = {
            "cadence": r["cadence"],
            "lp2": r["lp2"],
            "period_ms": r["period"] / 1000,
        }
        if p and not (p["error"] or r["error"]) and r["seq"] == p["seq"] + 1:
            if p["mode"] == r["mode"]:
                self.spans[f"mode_{r['mode']}_interval_ms"].append(
                    (r["us"] - p["us"]) / 1000
                )
            elif r["mode"] == 0:
                self.spans["observed_wake_gap_ms"].append((r["us"] - p["us"]) / 1000)
        for k in (
            "palms",
            "bus",
            "retries",
            "retry_failed",
            "immediate",
            "missedTotal",
            "valid",
            "short",
        ):
            c[k] = r[k]
        if r["error"] in ("stale", "offline", "stopped"):
            c["synthetic_cancels"] += 1
        c["samples"] = r["seq"] - c["synthetic_cancels"]
        for bit, label in (
            (8, "pad_ati_error"),
            (16, "pad_recalibrated"),
            (32, "lp_ati_error"),
            (64, "lp_recalibrated"),
        ):
            if r.get("health", 0) & bit:
                c[label] += 1
        if r["error"]:
            c["observed_" + r["error"]] += 1
        self.recent["valid"].append((ns, (r["us"], r["valid"])))
        if p and r["seq"] == p["seq"] + 1 and not (r["error"] or p["error"]):
            self.measure("read_ms", ns, (r["us"] - p["us"]) / 1000)
        n = len(active(r))
        if (
            n
            and not r["error"]
            and r["mode"] == 0
            and p
            and not p["error"]
            and p["mode"] == 0
            and len(active(p)) == n
            and not r["lost"]
            and r["valid"] - p["valid"] == r["seq"] - p["seq"]
        ):
            # Cumulative counters retain the source rate when BLE coalesces motion.
            self.spans[f"active_{n}"].append(
                (
                    (r["us"] - p["us"]),
                    r["seq"] - p["seq"],
                    r["cycle"],
                    r["missedTotal"] - p["missedTotal"],
                )
            )

    def snapshot(self, now):
        def window(key):
            q = self.recent[key]
            while q and q[0][0] < now - WINDOW_NS:
                q.popleft()
            return [x for _, x in q]

        valid = window("valid")
        rate = None
        if len(valid) > 1 and valid[-1][0] > valid[0][0]:
            rate = round(
                1e6 * (valid[-1][1] - valid[0][1]) / (valid[-1][0] - valid[0][0]), 1
            )
        b = window("ble_interval_ms")
        delta = window("ble_minus_usb_ms")
        return {
            "totals": dict(self.totals),
            "link": self.link,
            "poll": self.poll,
            "pair": self.last_pair,
            "seq": {s: r["seq"] for s, r in self.prev.items()},
            "rate": rate,
            "bleHz": round(1000 * len(b) / sum(b), 1) if b and sum(b) > 0 else None,
            "jitter": round(pstdev(b), 2) if b else None,
            "intervals": stats(b),
            "delta": stats(delta),
            "plot": [round(x, 2) for x in delta],
            "hist": [sum(i * 5 <= x < (i + 1) * 5 for x in b) for i in range(8)]
            + [sum(x >= 40 for x in b)],
            "reads": [round(x, 2) for x in window("read_ms")],
            "queue": stats(window("queue_ms")),
            "completion": stats(window("submit_to_callback_ms")),
        }

    def summary(self):
        doc = {
            "profile": self.profile,
            "mode": self.mode,
            "policy": self.policy,
            "totals": dict(self.totals),
            "last_link": self.link,
            "poll": self.poll,
            "adaptive_packets": dict(self.reasons) if self.policy == "adaptive" else {},
            "link_packets": dict(self.links),
            "ble_minus_usb_by_count_ms": {
                n: stats(span) for n, span in self.match_by_count.items()
            },
            "active": {},
            "distributions": {},
        }
        for k, span in self.spans.items():
            if k.startswith("active_"):
                dt, steps, cycles, miss = zip(*span)
                doc["active"][k[7:]] = {
                    "intervals": len(dt),
                    "valid_read_hz": round(1e6 * sum(steps) / sum(dt), 2),
                    "consecutive_ms": stats(
                        [d / 1000 for d, s in zip(dt, steps) if s == 1]
                    ),
                    "cycle_ms": stats(cycles),
                    "missed": sum(miss),
                }
            else:
                doc["distributions"][k] = stats(span)
                if k.endswith("_interval_ms") and sum(span) > 0:
                    doc["distributions"][k]["rate_hz"] = round(
                        1000 * len(span) / sum(span), 2
                    )
        return doc
