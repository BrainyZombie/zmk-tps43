"""Regenerate measured hardware summaries from the saved unmodified wire bytes."""

import itertools
from collections import defaultdict
from pathlib import Path

from analyze import parse, require, stats, summarize

ROOT = Path(__file__).resolve().parent / "results/hardware"


def contacts(f):
    return {e["id"]: e for e in f["events"] if e["phase"] != "lift"}


def runs(frames):
    # Runs of the exact same active IDs. No bridging invalid samples.
    return [
        list(rows)
        for _, rows in itertools.groupby(
            frames, lambda f: tuple(sorted(contacts(f))) if f["valid"] else None
        )
    ]


def describe(name, frames):
    bycount = defaultdict(list)
    for row in frames:
        if row["valid"] and row["count"] and row["mode"] == 0:
            bycount[row["count"]].append(row)
    for n, group in sorted(bycount.items()):
        dt = [
            b["time_us"] - a["time_us"]
            for a, b in itertools.pairwise(group)
            if b["seq"] == a["seq"] + 1
        ]
        if not dt:
            continue
        print(
            " ",
            n,
            "contact(s)",
            len(group),
            "samples. Consecutive read intervals us",
            stats(dt),
            "cycle ms",
            stats(f["cycle_ms"] for f in group),
            "RR_MISSED",
            sum(f["rr_missed"] for f in group),
        )
    groups = runs(frames)
    for a, b in itertools.pairwise(groups):
        before, after = contacts(a[-1]), contacts(b[0])
        if not (
            after
            and after.keys() < before.keys()
            and min(before) not in after
            and len(b) > 5
        ):
            continue
        print(
            "  First ID lifted at",
            b[0]["time_us"],
            "us, IDs",
            sorted(before),
            "->",
            sorted(after),
            "slots",
            [e["slot"] for e in after.values()],
            "run lengths",
            len(a),
            len(b),
            "subsequent moves",
            {i: sum(contacts(f)[i]["phase"] == "move" for f in b) for i in after},
        )
    for n in bycount:
        streak = max(
            (g for g in groups if len(contacts(g[0])) == n), key=len, default=[]
        )
        if streak:
            print(
                "  Longest stable",
                n,
                "contact interval",
                len(streak),
                "frames",
                streak[0]["time_us"],
                streak[-1]["time_us"],
                "us. IDs and XY spans",
                {
                    i: tuple(
                        max(v) - min(v)
                        for v in (
                            [contacts(x)[i][key] for x in streak] for key in ("x", "y")
                        )
                    )
                    for i in contacts(streak[0])
                },
            )


def main():
    for p in sorted(ROOT.glob("*.wire")):
        if p.name == "idle10.wire" or not p.with_suffix(".json").exists():
            continue
        info, frames, stop = parse(p.read_bytes())
        require(stop == "complete", str(p))
        r = summarize(info, frames, stop)
        print(
            p.stem,
            "polls",
            r["scheduled_polls"],
            "skipped",
            r["skipped_deadlines"],
            "attempts",
            r["read_attempts"],
            r["states"],
            "counts",
            r["counts"],
            "equal adjacent reports",
            r["adjacent_equal_reports"],
        )
        describe(p.stem, frames)
        if p.stem == "touch-3":
            held = [contacts(f)[1] for f in frames if 0 <= f["time_us"] < 3000000]
            print(
                "  First three seconds, ID 1",
                {k: stats(e[k] for e in held) for k in ("x", "y", "area", "strength")},
            )
    print("Hardware only. Idle10 excluded as a preliminary unguarded recording.")


if __name__ == "__main__":
    main()
