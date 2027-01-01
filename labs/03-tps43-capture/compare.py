"""Compare the saved 100 kHz recordings and the fast run's aggregate-only snapshot."""

import itertools
import json

from analyze import parse, require
from evidence import ROOT


def main():
    prior = {i: [] for i in range(1, 5)}
    for file in sorted([*ROOT.glob("touch-*.wire"), *ROOT.glob("triangle-*.wire")]):
        _, fs, _ = parse(file.read_bytes())
        for a, b in itertools.pairwise(fs):
            n = b.get("count")
            if (
                n
                and n == a.get("count")
                and a["valid"]
                and b["valid"]
                and a["mode"] == b["mode"] == 0
            ):
                prior[n].append(b["time_us"] - a["time_us"])
    fast = json.loads((ROOT / "fast-motion.json").read_text())
    require(fast["profile"] == [390, 6, 5, 9, 16, 12, 25], "wrong run")
    print(
        "Contacts | Prior intervals | Prior reads/s | Fast intervals | Fast reads/s | Fast p95 ms | Median sensor ms"
    )
    for n, dt in prior.items():
        b = fast["active"][str(n)]
        print(
            n,
            len(dt),
            round(1e6 * len(dt) / sum(dt), 1),
            b["n"],
            b["read_hz"],
            b["p95_us"] / 1000,
            b["cycle_ms"],
            sep=" | ",
        )
    print("Fast run totals", fast["totals"])
    print(
        "Different movement trials. Fast data are counters only, with no saved coordinates."
    )


if __name__ == "__main__":
    main()
