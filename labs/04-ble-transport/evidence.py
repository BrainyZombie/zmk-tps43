"""Validate and summarize saved trial aggregates, without touching a device."""

import json
from pathlib import Path

from wire import require

# Historical 4B1 trial, independent of future build profiles.
REFERENCE = [390, 6, 8, 9, 13, 9, 15]


def report(path):
    doc = json.loads(path.read_text())
    t = doc["totals"]
    dist = doc["distributions"]
    active = doc["active"]
    print(
        path.name,
        doc["mode"],
        doc["policy"],
        doc["profile"],
        "reference" if doc["profile"] == REFERENCE else "alternate",
    )
    require(
        0 <= t["valid"] <= t["samples"]
        and t["palms"] + t["bus"] <= t["samples"] - t["valid"],
        "source counts",
    )
    print(
        "  valid",
        t["valid"],
        "/",
        t["samples"],
        "palms",
        t["palms"],
        "bus",
        t["bus"],
        "retries",
        t["retries"],
        "missed",
        t["missedTotal"],
    )
    for src in ("usb", "ble"):
        if src not in t:
            continue
        print(
            " ",
            src,
            t[src],
            "gaps",
            t[src + "_lost"],
            "bad",
            t.get(src + "_bad", 0),
            "down/lift/partial",
            *(t.get(src + "_" + p, 0) for p in ("down", "lift", "partial")),
        )
    if "ble" in t:
        require(
            doc["last_link"]["mtu"] >= 155
            and t["epochs"] == t["sync"] + t["missing_sync"],
            "link or sync",
        )
        print(
            " ",
            doc["last_link"],
            "sync",
            t["sync"],
            "replaced",
            t["replaced"],
            "overflow",
            t["overflow"],
            "rejected",
            t["rejected"],
        )
    if doc["mode"] == "compare":
        require(
            t.get("matched", 0) <= min(t.get("usb", 0), t.get("ble", 0)),
            "invalid pair count",
        )
        print(
            "  matched",
            t.get("matched", 0),
            "timestamp mismatches",
            t.get("mismatch", 0),
        )
    for n in sorted(active):
        a = active[n]
        require(
            a["intervals"] >= a["consecutive_ms"].get("n", 0), "invalid interval counts"
        )
        print(
            " ",
            n,
            "slots",
            a["valid_read_hz"],
            "valid reads/s",
            a["intervals"],
            "intervals",
        )
    for k in (
        "ble_interval_ms",
        "ble_minus_usb_ms",
        "read_to_enqueue_ms",
        "queue_ms",
        "submit_to_callback_ms",
        "depth",
    ):
        if k in dist:
            print(" ", k, dist[k])
    print()


if __name__ == "__main__":
    for path in sorted(Path("results/hardware").glob("*.json")):
        report(path)

    reference = [
        json.loads(Path(f"results/hardware/compare-{k}.json").read_text())
        for k in ("all", "latest", "coalesced")
    ]
    for d in reference:
        t = d["totals"]
        require(
            d["profile"] == REFERENCE and d["mode"] == "compare", "baseline settings"
        )
        require(
            t["ble"] == t["matched"] == d["distributions"]["ble_minus_usb_ms"]["n"],
            "unmatched notifications",
        )
        require(
            all(t[f"usb_{k}"] == t[f"ble_{k}"] for k in ("down", "lift", "partial")),
            "transition counts differ",
        )
        require(
            not any(
                t.get(k)
                for k in (
                    "ble_lost",
                    "usb_lost",
                    "usb_bad",
                    "ble_bad",
                    "overflow",
                    "rejected",
                    "unexplained_gap_events",
                    "missing_sync",
                )
            ),
            "delivery fault",
        )
        require(
            d["last_link"]["mtu"] == 247 and d["last_link"]["interval_ms"] == 15,
            "negotiation",
        )
    print(
        "Reference comparison totals",
        {
            k: sum(d["totals"][k] for d in reference)
            for k in ("matched", "ble_down", "ble_lift", "ble_partial", "replaced")
        },
    )
