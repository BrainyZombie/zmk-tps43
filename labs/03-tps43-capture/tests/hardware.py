"""Assertions about the saved physical runs. These never touch the controller."""

from analyze import parse, require
from evidence import ROOT, contacts


def load(name):
    info, frames, stop = parse((ROOT / (name + ".wire")).read_bytes())
    require(
        stop == "complete"
        and info["xy_limits"] == [1024, 1024]
        and info["max_contacts"] == 4,
        "unexpected physical trace",
    )
    return frames


def survivors(rows, seq, removed, slots, length):
    before = contacts(rows[seq - 1])
    require(min(before) == removed and len(before) == len(slots) + 1, "pre-lift IDs")
    require(
        any(e["phase"] == "lift" and e["id"] == removed for e in rows[seq]["events"]),
        "missing lift",
    )
    for f in rows[seq : seq + length]:
        current = contacts(f)
        require(
            f["valid"]
            and not f["gap"]
            and {k: e["slot"] for k, e in current.items()} == slots,
            "contact changed after partial lift",
        )
    require(len(rows) >= seq + length, "truncated run")


edge = load("touch-3")
held = [contacts(f)[1] for f in edge if f["time_us"] < 3000000]
require(len(held) == 225, "hold")
for key, span in [("x", (14, 1016)), ("y", (7, 1015))]:
    values = [contacts(f)[1][key] for f in edge if 1 in contacts(f)]
    require((min(values), max(values)) == span, key)
multi = load("touch-6")
i = next(f["seq"] for f in multi if f["time_us"] == 9135620)
survivors(multi, i, 5, {9: 3}, 42)
four = [f for f in multi if 6813842 <= f["time_us"] <= 7761993]
require(
    len(four) == 52 and all(set(contacts(f)) == {5, 7, 9, 10} for f in four), "four IDs"
)
triangle = load("triangle-3")
survivors(triangle, 441, 9, {12: 1, 11: 2}, 15)
survivors(triangle, 486, 11, {13: 0, 12: 1}, 191)
require(
    all(contacts(f)[i]["phase"] == "move" for i in (12, 13) for f in triangle[486:677]),
    "motion",
)
require(not contacts(triangle[677]), "release")
print(
    "Recorded hardware: hold, edge sweep, four simultaneous slots and three first-ID lifts verified"
)
for name, bad in [
    ("pointer-before", 24),
    ("pointer-zero", 0),
    ("pointer-zero8", 0),
    ("pointer-after", 24),
]:
    rows = load(name)
    require(sum(f["error"] == "alignment" for f in rows) == bad, name)
    require(all(not f["events"] for f in rows), "idle contact")
    require(
        sum(f["valid"] for f in rows) + bad == (1500 if name.endswith("8") else 1200),
        name,
    )
print("Recorded hardware: address alignment A/B/A and 8 ms idle runs verified")
