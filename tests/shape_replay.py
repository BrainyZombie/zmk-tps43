"""Optional macOS host replay against the last fixed-profile encoder.
Run from the repository root. Set TPS43_REPLAY_DIR to the private hardware fixture directory if needed.
"""

import ctypes as ct
import json
import os
import struct
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import median

if not __debug__:
    raise RuntimeError("Run replay checks without Python optimization")

rows = defaultdict(list)
fixtures = Path(
    os.environ.get("TPS43_REPLAY_DIR", "labs/03-tps43-capture/results/hardware")
)
if "TPS43_REPLAY_DIR" not in os.environ and not any(fixtures.glob("*.jsonl")):
    fixtures = Path("../tps43-capture-lab/results/hardware")
for f in fixtures.glob("*.jsonl"):
    for line in f.open():
        for p in json.loads(line).get("events", []):
            rows[f.stem, p["id"]].append(p)
if len(rows) != 62:
    raise RuntimeError(
        "Expected 62 private contact tracks. Set TPS43_REPLAY_DIR to the fixture directory."
    )
with tempfile.TemporaryDirectory() as tmp:
    old_src = Path(tmp) / "fixed.c"
    old_src.write_bytes(
        subprocess.check_output(["git", "show", "e3f4636:src/apple/encoder.c"])
    )
    encoders = []
    for i, src in enumerate([old_src, Path("src/apple/encoder.c")]):
        dylib = Path(tmp) / f"encoder{i}.dylib"
        subprocess.run(
            [
                "clang",
                "-dynamiclib",
                "-fshort-enums",
                # Keep full geometry here to isolate the 5A2 shape comparison.
                "-DCONFIG_TPS43_APPLE_WIDTH_MM=150",
                "-DCONFIG_TPS43_APPLE_HEIGHT_MM=90",
                "-Isrc/sensor",
                "-Isrc/apple",
                str(src),
                "-o",
                str(dylib),
            ],
            check=True,
        )
        func = ct.CDLL(str(dylib)).apple_frame
        func.restype = ct.c_bool
        func.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_void_p]
        encoders.append(func)
a, b = encoders
profiles = []
for track in rows.values():
    enc = [ct.create_string_buffer(64), ct.create_string_buffer(64)]
    for i, p in enumerate(track):
        data = bytearray(112)
        struct.pack_into("<QB3xI", data, 0, i * 10000, 0, 1)
        struct.pack_into(
            "<IHHHBBB",
            data,
            16,
            p["id"],
            p["x"],
            p["y"],
            p["strength"],
            p["area"],
            p["slot"],
            ["down", "move", "hold", "lift"].index(p["phase"]),
        )
        result = []
        for fun, e in zip((a, b), enc):
            r = ct.create_string_buffer(58)
            assert fun(e, bytes(data), r)
            result.append(r.raw)
        old, new = result
        assert old[:15] == new[:15] and old[19:] == new[19:]
        if p["phase"] == "lift":
            assert new == old and new[15:19] == bytes(4)
        else:
            profiles.append(tuple(new[15:19]))
print(
    "Recorded contact lifetimes",
    len(rows),
    "non-lift samples",
    len(profiles),
    "lifts",
    sum(map(len, rows.values())) - len(profiles),
)
print(
    "Major, minor, size, pressure min/median/max",
    [(min(x), median(x), max(x)) for x in zip(*profiles)],
)
print("All bytes outside the four contact fields unchanged. Lift fields zero.")
