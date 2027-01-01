"""Build the standalone replay from hardware only. No serial or browser automation."""

import json
from pathlib import Path

from analyze import parse

root = Path(__file__).resolve().parent
_, frames, _ = parse((root / "results/hardware/triangle-3.wire").read_bytes())
rows = [
    [
        f["seq"],
        f["time_us"],
        [
            [e[k] for k in ("id", "slot", "phase", "x", "y", "strength", "area")]
            for e in f["events"]
        ],
    ]
    for f in frames[430:678]
]
assert all(f["valid"] for f in frames[430:678])
page = (
    (root / "replay.template.html")
    .read_text()
    .replace("/*MEASURED*/", json.dumps(rows, separators=(",", ":")))
)
(root / "results/replay.html").write_text(page)
