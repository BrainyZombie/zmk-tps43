"""Binary CDC packets and volatile settings. No raw motion logs."""

import struct
import time
import zlib
from collections import Counter
from statistics import median

from analyze import ERRORS, checked, probe, require
from capture import ask


def settings(port, values=None):
    args = "" if values is None else " " + bytes(values).hex()
    result = checked(ask(port, "tune" + args))
    require(result[0] == "T" and len(result) == 3, "bad settings packet")
    require(result[1] == "0", f"Settings rejected ({result[1]}). Readback {result[2]}")
    actual = list(bytes.fromhex(result[2]))
    require(
        len(actual) == 6 and (values is None or actual == list(values)),
        "Settings mismatch",
    )
    return actual


def decode(packet):
    require(
        len(packet) == 64
        and packet[:2] == b"T6"
        and zlib.crc32(packet[:60]) == int.from_bytes(packet[60:], "little"),
        "Packet CRC",
    )
    seq, stamp, c, flags = struct.unpack_from("<HIBB", packet, 2)
    err = ERRORS[c] if flags & 32 and 0 < c < len(ERRORS) else None
    points = []
    for i in range(5):
        ident, x, y, strength, area, phase = struct.unpack_from(
            "<HHHHBB", packet, 10 + 10 * i
        )
        if ident:
            require(phase < 3 and strength and not err, "Bad live contact")
            points.append([i, ident, phase, x, y, strength, area])
    return {
        "seq": seq,
        "us": stamp,
        "cycle": 0 if err else c,
        "mode": flags & 7,
        "retry": int(bool(flags & 8)),
        "missed": int(bool(flags & 16)),
        "error": err,
        "points": points,
    }


def packets(port, speed, direct=True):
    code = [100, 250, 390].index(speed) + (0 if direct else 3)
    cfg = probe(checked(ask(port, "fast" + str(code))))
    require(not cfg["rc"], "Probe failed before streaming")
    start = time.monotonic()
    last = None
    corrupt = 0
    try:
        while True:
            if time.monotonic() - start > 0.35:
                port.write(b"~")
                start = time.monotonic()
            packet = port.read(64)
            require(len(packet) == 64, "Live stream interrupted")
            try:
                row = decode(packet)
            except ValueError:
                corrupt += 1
                require(corrupt < 4, "USB integrity failure")
                continue
            corrupt = 0
            row["lost"] = 0 if last is None else (row["seq"] - last - 1) & 65535
            last = row["seq"]
            yield row
    finally:
        if port.is_open:
            port.write(b"!")
            time.sleep(0.09)
            port.reset_input_buffer()


def trial(port, speed, direct, seconds):
    stream = packets(port, speed, direct)
    counts = Counter()
    cycles = Counter()
    durations = []
    prev = None
    try:
        for r in stream:
            if prev is not None:
                durations.append(r["us"] - prev)
            prev = r["us"]
            counts[r["error"] or "ok"] += 1
            counts["retries"] += r["retry"]
            counts["lost"] += r["lost"]
            cycles[r["cycle"]] += 1
            if r["us"] >= seconds * 1e6:
                break
    finally:
        stream.close()
    print(
        speed,
        direct,
        counts,
        "cycles",
        cycles.most_common(5),
        "interval",
        median(durations),
        flush=True,
    )
