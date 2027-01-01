"""Check the viewer against the actual ARM encoder with a simulated bus."""

from pathlib import Path

from live import decode

lines = Path("build/live-simulated.wire").read_bytes().splitlines(keepends=True)[1:]
frames = [decode(line) for line in lines]
assert [row["seq"] for row in frames] == list(range(len(lines)))
assert sum(row["retry"] for row in frames) == 1
assert frames[88]["points"][0][:3] == [0, 1, 3]
assert [e[:2] for e in frames[89]["points"]] == [[2, 2], [4, 3]]
assert any(row["error"] == "alignment" for row in frames)
assert any(len(row["points"]) == 5 for row in frames)
try:
    decode(lines[0].replace(b"L 0 ", b"L 9 "))
except ValueError:
    pass
else:
    raise AssertionError("damaged live frame passed CRC check")
print("Live packet CRC, sparse contacts, retry, alignment and lift passed")
