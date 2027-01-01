"""Validate saved TPS43 serial bytes and export neutral JSONL frames."""

import argparse
import itertools
import json
import struct
import zlib
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median, pstdev

ERRORS = [
    "ok",
    "read",
    "close",
    "reset",
    "tuning",
    "palm",
    "excess",
    "count",
    "range",
    "mode",
    "alignment",
]
PHASES = ["down", "move", "hold", "lift"]


def require(test, msg):
    if not test:
        raise ValueError(msg)


def checked(line):
    require(line.endswith(b"\n"), "unterminated serial line")
    data, crc = line.rstrip(b"\r\n").rsplit(b" ", 1)
    require(crc == b"%08x" % zlib.crc32(data), "bad serial CRC")
    return data.decode("ascii").split()


def probe(fields):
    tag, rc, period, powered, retries, ack, ident, rates, xy, status = fields
    require(
        tag == "P"
        and tuple(map(len, (ident, rates, xy, status)))
        in ((14, 44, 18, 4), (14, 44, 28, 4)),
        "probe format",
    )
    product, project, major, minor, loader = struct.unpack(
        ">HHBBB", bytes.fromhex(ident)
    )
    r = bytes.fromhex(rates)
    cfg = bytes.fromhex(xy)
    x, y = struct.unpack(">HH", cfg[5:9])
    if cfg[0] & 4:
        x, y = y, x
    return {
        "rc": int(rc),
        "period_us": int(period),
        "vcc_enabled_by_lab": bool(int(powered)),
        "retries": int(retries),
        "ack_reset": bool(int(ack)),
        "product": product,
        "project": project,
        "version": [major, minor],
        "bootloader": loader,
        "rates_ms": struct.unpack(">5H", r[:10]),
        "timeout_ms": r[16],
        "config": r[20:].hex(),
        "event_mode": bool(r[21] & 1),
        "default_read": cfg[12:14].hex() or None,
        "xy_config": cfg[0],
        "max_contacts": cfg[1],
        "xy_limits": [x, y],
        "status": status,
    }


def parse(wire):
    lines = wire.splitlines(keepends=True)
    require(len(lines) >= 2, "incomplete capture")
    header = checked(lines[0])
    info = probe(header)
    period = info["period_us"]
    require(
        info["rc"] == 0 and period in (6000, 8000, 10000, 16000),
        "failed probe or period",
    )
    require(
        (info["product"], info["project"], info["version"][0]) == (58, 15, 2),
        "unexpected identity",
    )
    end, total, stop = checked(lines[-1])
    require(
        end == "END"
        and int(total) == len(lines) - 2
        and stop in ("complete", "capacity", "bus", "reset"),
        "missing records or end marker",
    )
    frames = []
    for i, line in enumerate(lines[1:-1]):
        s = checked(line)
        require(s[0] == "S" and int(s[1]) == i, f"sequence break at {i}")
        due, attempt, start, t, finish, rc, close = map(int, s[2:9])
        raw = None if s[9] == "-" else bytes.fromhex(s[9])
        code, gap = map(int, s[10:12])
        require(
            0 <= code < len(ERRORS) and gap in (0, 1) and 0 <= start <= t <= finish,
            "invalid record",
        )
        prev = frames[-1] if frames else None
        require(
            0 <= due < 12000000
            and not due % period
            and (not prev or prev["end_us"] <= start),
            "invalid clock",
        )
        if attempt:
            require(
                attempt == 1
                and prev
                and prev["read_rc"]
                and not prev["attempt"]
                and prev["due_us"] == due,
                "invalid retry",
            )
        else:
            require(not prev or due > prev["due_us"], "duplicate scheduled poll")
        require(
            (rc and raw is None and code == 1)
            or (
                not rc
                and raw
                and len(raw) in (45, 57)
                and (code == 2 if close else code not in (1, 2))
            ),
            "inconsistent read",
        )
        events = []
        for event in s[12:]:
            slot, ident, phase, x, y, strength, area = map(int, event.split(","))
            require(
                0 <= slot < 5 and 0 <= phase < 4 and ident > 0 and not code,
                "invalid event",
            )
            events.append(
                {
                    "slot": slot,
                    "id": ident,
                    "phase": PHASES[phase],
                    "x": x,
                    "y": y,
                    "strength": strength,
                    "area": area,
                }
            )
        fields = {}
        original = raw
        if raw and len(raw) == 57:
            require(
                (raw[:7].hex() == header[6]) == (code != 10) or code == 2,
                "identity mismatch",
            )
            raw = raw[12:] if code != 10 else None
        if raw:
            fields = {
                "cycle_ms": raw[0],
                "mode": raw[3] & 7,
                "rr_missed": bool(raw[4] & 8),
                "count": raw[5],
                "relative": struct.unpack(">hh", raw[6:10]),
                "sys": raw[3:5].hex(),
            }
            if not code:
                active = {
                    j: struct.unpack_from(">HHHB", raw, 10 + j * 7) for j in range(5)
                }
                actual = {
                    e["slot"]: (e["x"], e["y"], e["strength"], e["area"])
                    for e in events
                    if e["phase"] != "lift"
                }
                require(
                    actual == {j: v for j, v in active.items() if v[2]}
                    and len(actual) == raw[5],
                    "decoded contact disagrees with raw data",
                )
        frames.append(
            dict(
                seq=i,
                due_us=due,
                attempt=attempt,
                start_us=start,
                time_us=t,
                end_us=finish,
                read_rc=rc,
                close_rc=close,
                raw=original.hex() if original else None,
                valid=not code,
                error=ERRORS[code],
                gap=bool(gap),
                events=events,
                **fields,
            )
        )
    return info, frames, stop


def stats(values):
    v = sorted(values)
    if not v:
        return None
    return {
        "n": len(v),
        "min": v[0],
        "median": median(v),
        "p95": v[(95 * len(v) - 1) // 100],
        "max": v[-1],
        "sd": round(pstdev(v), 3),
    }


def intervals(v):
    return stats(b - a for a, b in itertools.pairwise(v))


def rate(v):
    return (
        round(1e6 * (len(v) - 1) / (v[-1] - v[0]), 3)
        if len(v) > 1 and v[-1] > v[0]
        else None
    )


def summarize(info, frames, stop):
    polls = [f["start_us"] for f in frames if not f["attempt"]]
    good = [f for f in frames if f["valid"]]
    times = [f["time_us"] for f in good]
    period = info["period_us"]
    cycles = defaultdict(list)
    tracks = defaultdict(list)
    lifts = []
    previous = {}
    changes = []
    identical = 0
    rr = 0
    last = None
    for f in good:
        t = f["time_us"]
        cycles[f["mode"]].append(f["cycle_ms"])
        rr += f["rr_missed"]
        active = {e["id"]: e for e in f["events"] if e["phase"] != "lift"}
        for e in active.values():
            tracks[e["id"]].append((t, e))
        if (
            active
            and previous.keys() - active.keys()
            and active.keys() & previous.keys()
        ):
            lifts.append(
                {
                    "time_us": t,
                    "lifted": sorted(previous.keys() - active.keys()),
                    "survivors": sorted(active.keys() & previous.keys()),
                    "first_lifted": min(previous) not in active,
                    "gap": f["gap"],
                }
            )
        if last and (
            f["seq"] == last["seq"] + 1
            or (f["attempt"] and f["seq"] == last["seq"] + 2)
        ):
            identical += last["raw"][-90:] == f["raw"][-90:]
            if any(e["phase"] != "hold" for e in f["events"]):
                changes.append(t)
        previous, last = active, f
    contacts = {}
    for ident, track in tracks.items():
        contacts[ident] = dict(
            slot=track[0][1]["slot"],
            first_us=track[0][0],
            last_us=track[-1][0],
            moves=sum(e["phase"] == "move" for _, e in track),
            **{
                k: stats(e[k] for _, e in track) for k in ("x", "y", "strength", "area")
            },
        )
    expected = (
        12000000 // period
        if stop == "complete"
        else (frames[-1]["due_us"] // period + 1 if frames else 0)
    )
    starts = [f["start_us"] for f in frames]
    return {
        "probe": info,
        "stop": stop,
        "scheduled_polls": len(polls),
        "skipped_deadlines": expected - len(polls),
        "read_attempts": len(frames),
        "retries": len(frames) - len(polls),
        "states": dict(Counter(f["error"] for f in frames)),
        "valid_samples": len(good),
        "poll_hz": rate(polls),
        "attempt_hz": rate(starts),
        "valid_hz": rate(times),
        "poll_intervals_us": intervals(polls),
        "valid_intervals_us": intervals(times),
        "schedule_error_us": stats(
            f["start_us"] - f["due_us"] for f in frames if not f["attempt"]
        ),
        "read_and_close_us": stats(f["end_us"] - f["start_us"] for f in good),
        "cycle_ms_by_mode": {k: stats(v) for k, v in cycles.items()},
        "sensor_hz_by_mode": {
            k: round(1000 * len(v) / sum(v), 3) if min(v) > 0 and max(v) < 255 else None
            for k, v in cycles.items()
        },
        "rr_missed": rr,
        "adjacent_equal_reports": identical,
        "observed_xy_or_phase_changes": len(changes),
        "change_intervals_us": intervals(changes),
        "sensor_drops": None,
        "duplicate_sensor_cycles": None,
        "counts": dict(Counter(f["count"] for f in good)),
        "partial_lifts": lifts,
        "contacts": contacts,
    }


def export(path):
    info, frames, stop = parse(path.read_bytes())
    report = summarize(info, frames, stop)
    with path.with_suffix(".jsonl").open("w") as out:
        for frame in frames:
            print(json.dumps(frame, separators=(",", ":")), file=out)
    path.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("wire", type=Path)
    print(json.dumps(export(arg.parse_args().wire), indent=2))
