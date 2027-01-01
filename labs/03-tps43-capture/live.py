"""Read one verified USB CDC stream and pipe small JSON messages to the local viewer."""

import contextlib
import json
import sys
import time

import serial

from analyze import ERRORS, checked, probe, require
from capture import ask, find


def decode(line):
    fields = checked(line)
    require(fields[0] == "L" and 7 <= len(fields) <= 12, "live packet")
    seq, stamp, cycle, mode, retry, err = map(int, fields[1:7])
    require(0 <= err < len(ERRORS) and retry in (0, 1), "bad flags")
    points = []
    for word in fields[7:]:
        slot, ident, phase, x, y, strength, area = map(int, word.split(","))
        require(0 <= slot < 5 and 0 <= phase <= 3 and not err, "bad contact")
        points.append([slot, ident, phase, x, y, strength, area])
    return {
        "seq": seq,
        "us": stamp,
        "cycle": cycle,
        "mode": mode,
        "retry": retry,
        "error": ERRORS[err] if err else None,
        "points": points,
    }


def frames():
    with contextlib.redirect_stdout(sys.stderr):
        name = find()
    with serial.Serial(
        name, 115200, timeout=2, write_timeout=0.5, exclusive=True
    ) as port:
        time.sleep(0.18)
        require(
            checked(ask(port, "status")) == ["TPS43/5"], "Live firmware v5 required"
        )
        cfg = probe(checked(ask(port, "probe")))
        require(not cfg["rc"], "Sensor probe failed")
        if cfg["event_mode"]:
            cfg = probe(checked(ask(port, "stream")))
            require(not cfg["rc"] and not cfg["event_mode"], "Cannot enable streaming")
        if cfg["default_read"] == "000d":
            cfg = probe(checked(ask(port, "pointer-zero")))
        require(
            not cfg["rc"] and cfg["default_read"] == "0000",
            "Check sensor address alignment",
        )
        cfg = probe(checked(ask(port, "live")))
        require(not cfg["rc"], "Sensor setup incomplete")
        yield {"bounds": cfg["xy_limits"], "max": cfg["max_contacts"]}
        heartbeat = time.monotonic()
        previous = None
        damaged = 0
        try:
            while True:
                now = time.monotonic()
                if now - heartbeat > 0.35:
                    port.write(b"~")
                    heartbeat = now
                line = port.read_until(b"\n", 384)
                require(line, "Stream stopped")
                try:
                    sample = decode(line)
                except (ValueError, IndexError):
                    damaged += 1
                    require(damaged < 10, "Corrupt stream")
                    continue
                damaged = 0
                seq = sample["seq"]
                sample["lost"] = (
                    0 if previous is None else ((seq - previous - 1) & 0xFFFFFFFF)
                )
                previous = seq
                yield sample
        finally:
            if port.is_open:
                with contextlib.suppress(serial.SerialException):
                    port.write(b"!")


def main():
    while True:
        try:
            for item in frames():
                print(json.dumps(item, separators=(",", ":")), flush=True)
        except (ValueError, serial.SerialException) as e:
            print(json.dumps({"offline": str(e)}), flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
