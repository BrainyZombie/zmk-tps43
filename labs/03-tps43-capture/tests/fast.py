"""Offline packet and profile checks for the release viewer."""

from pathlib import Path

from live import allowed
from turbo import decode

raw = Path("build/fast.bin").read_bytes()
frames = [decode(raw[i : i + 64]) for i in range(0, len(raw), 64)]
assert [r["seq"] for r in frames] == list(range(len(frames)))
assert len(frames) > 200
assert frames[88]["points"][0][:3] == [2, 2, 2]
assert frames[88]["points"][1][:3] == [4, 3, 1]
assert sum(f["retry"] for f in frames) == 1
assert sum(f["error"] == "alignment" for f in frames) == 1
assert any(len(f["points"]) == 5 for f in frames)
assert any(f["missed"] for f in frames)
for bad in [raw[:63], raw[:50] + bytes([raw[50] ^ 1]) + raw[51:64]]:
    try:
        decode(bad)
    except ValueError:
        pass
    else:
        raise AssertionError("corrupt packet accepted")
fast = [390, 6, 5, 9, 16, 12, 25]
assert allowed(fast) and allowed([100, 13, 3, 11, 16, 12, 25])
for i, v in enumerate([500, 3, 20, 0, 2, 40, 0]):
    bad = fast.copy()
    bad[i] = v
    assert not allowed(bad)
print(
    "Binary stream, sparse slots, retries, header guard, CRC and bounded profiles passed"
)
