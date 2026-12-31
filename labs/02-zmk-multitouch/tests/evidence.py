"""Check recorded macOS observations offline, independently of the serial replies."""
from pathlib import Path
from statistics import median
from itertools import pairwise

RESULTS = Path(__file__).resolve().parents[1] / "results"


def inspect(stage):
    raw = (RESULTS / f"{stage}.log").read_text().splitlines()
    rows = [line.split() for line in raw]
    start = next(i for i, row in enumerate(rows) if row[2] == "scroll")
    rows = rows[start:]  # exclude entering full screen during setup
    completed = []
    for kind in ("scroll", "magnify"):
        group = []
        for row in rows:
            if row[2] != kind:
                continue
            phase = int(row[4])
            if phase == 32:  # possible gesture
                group = []
            group.append(row)
            if phase == 16:  # cancelled scroll when magnification wins
                group = []
            if phase == 8:
                completed.append(group)
                group = []
    assert [g[0][2] for g in completed] == ["scroll", "scroll", "magnify", "magnify"]
    print(stage)
    for i, group in enumerate(completed):
        active = [r for r in group if r[4] != "32"]
        assert [r[4] for r in active] == ["1"] + ["4"] * (len(active)-2) + ["8"]
        assert len(active) >= 30 and all(row[1] == "B" for row in group)
        if i < 2:
            assert all(r[6] == "1" and r[5] == "0" for r in group)
        delta = sum(float(r[3]) for r in group)
        assert delta * (-1)**i > 0
        gaps = [(float(b[0])-float(a[0]))*1000 for a,b in pairwise(active)]
        print(f"  {group[0][2]} {len(group)} events, sum {delta:+.4f}, "
              f"active median {median(gaps):.2f} ms, max {max(gaps):.2f} ms")
    keys = [row for row in rows if row[2] in ("K-down", "K-up")]
    if stage == "pad":
        assert not keys
    else:
        assert [k[2] for k in keys] == ["K-down", "K-up"] and all(k[1] == "B" for k in keys)
        down, up = [float(k[0]) for k in keys]
        moving = [float(r[0]) for r in completed[0] if float(r[3])]
        counts = (sum(t < down for t in moving), sum(down < t < up for t in moving),
                  sum(t > up for t in moving))
        assert all(counts)
        print(f"  K held {(up-down)*1000:.2f} ms, moving before/during/after {counts}")
    states = [row for row in rows if row[2] == "state"]
    assert not any(float(row[0]) <= float(completed[-1][-1][0]) for row in states)
    # First exposure of the inactive window, retraction, then the committed swipe.
    assert all(row[1] == "A" and row[3:5] == ["key=0", "active=0"] for row in states[:3])
    assert [row[6] for row in states[:3]] == ["visible=1", "visible=0", "visible=1"]
    spaces = [float(row[0]) for row in rows if row[2]=="active-space-changed"]
    assert len(spaces) == 2 and spaces[0] > float(states[2][0])
    focused = [row[1] for row in states if row[3:5] == ["key=1","active=1"] and row[6:] == ["visible=1","inside=1"]]
    assert focused == ["A", "B"], focused
    print(f"  partial exposure {float(states[1][0])-float(states[0][0]):.3f} s, two switches B to A to B")
    hid = (RESULTS / f"{stage}-hid.txt").read_text()
    assert "AppleMultitouchTrackpadHIDEventDriver > AppleMultitouchDevice" in hid
    assert ("usage=(1, 6)" in hid) == (stage != "pad")
    assert len({r.split()[0] for r in hid.splitlines() if "usage=(" in r}) == 1
    status = (RESULTS / f"{stage}-status.txt").read_text()
    assert "CDC only" in status and "profile=1 sec=2 mtu=247 interval=12 touch=1" in status
    assert f"keyboard={int(stage!='pad')}" in status


if __name__ == "__main__":
    for trial in ("pad", "combo", "reconnected"):
        inspect(trial)
    assert (RESULTS/"reconnected-full.log").read_bytes() == (
        (RESULTS/"combo.log").read_bytes() + (RESULTS/"reconnected.log").read_bytes()
    )
