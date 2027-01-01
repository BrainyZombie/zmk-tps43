"""Transport-independent sample parser. Times are MCU microseconds or Mac monotonic ns."""

import struct
import zlib

ERRORS = [
    None,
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
    "stale",
    "offline",
    "stopped",
]
MAGIC = b"T4B4"
LIFECYCLE_MAGIC = b"T4B6"
TAGS = (MAGIC, LIFECYCLE_MAGIC)
CANCEL = 4
SIZE = 176
META = [
    "valid",
    "missedTotal",
    "palms",
    "bus",
    "retries",
    "short",
    "epoch",
    "serial",
    "replaced",
    "overflow",
    "rejected",
    "enqueue",
    "submit",
    "doneSeq",
    "done",
    "mtu",
    "interval",
]


def require(test, msg):
    if not test:
        raise ValueError(msg)


def checked(line):
    require(line.endswith(b"\n"), "No complete CDC response")
    data, crc = line.rstrip(b"\r\n").rsplit(b" ", 1)
    require(crc == b"%08x" % zlib.crc32(data), "Bad serial CRC")
    return data.decode("ascii").split()


def decode(packet, source, ns, run):
    require(
        len(packet) == SIZE
        and packet[:4] in TAGS
        and zlib.crc32(packet[:-4]) == int.from_bytes(packet[-4:], "little"),
        "Bad frame",
    )
    session, seq, us, cycle, flags, error, depth = struct.unpack_from(
        "<IIQ4B", packet, 4
    )
    lifecycle = packet[:4] == LIFECYCLE_MAGIC
    require(
        session == run and seq and (error < len(ERRORS) if lifecycle else error <= 10),
        "Wrong session or flags",
    )
    fields = dict(zip(META, struct.unpack_from("<15IHH", packet, 84), strict=True))
    period, expired, switches, lp2, health, cadence, reason = struct.unpack_from(
        "<IIIBBBB", packet, 148
    )
    require(
        health & ~0x78 == 0
        and (lifecycle or not health)
        and cadence <= 1
        and reason <= 3
        and 10 <= lp2 <= 250
        and lp2 % 5 == 0
        and 3500 <= period <= 255000,
        "Invalid timing fields",
    )
    failed, immediate = struct.unpack_from("<II", packet, 164)
    require(
        failed <= fields["retries"] <= seq and immediate < seq, "Invalid retry counts"
    )
    fields.update(
        health=health,
        retry_failed=failed,
        immediate=immediate,
        period=period,
        expired=expired,
        switches=switches,
        lp2=lp2,
        cadence=cadence,
        reason=reason,
    )
    points = []
    for i in range(5):
        ident, x, y, strength, area, phase = struct.unpack_from(
            "<IHHHBB", packet, 24 + 12 * i
        )
        if ident:
            require(
                strength
                and max(x, y) <= 1024
                and (
                    (not error and phase <= 3)
                    or (
                        lifecycle
                        and phase == CANCEL
                        and ERRORS[error]
                        in ("palm", "excess", "reset", "stale", "offline", "stopped")
                    )
                ),
                "Invalid contact",
            )
            points.append([i, ident, phase, x, y, strength, area])
    sync = bool(flags & 64)
    if source == "ble":
        require(
            fields["mtu"] >= SIZE + 3 and fields["epoch"] and fields["serial"],
            "Invalid link",
        )
        require(
            sync == (fields["serial"] == 1) and (not sync or not (points or error)),
            "Invalid sync",
        )
    return dict(
        fields,
        source=source,
        ns=ns,
        seq=seq,
        us=us,
        cycle=cycle,
        mode=flags & 7,
        retry=int(bool(flags & 8)),
        missed=int(bool(flags & 16)),
        gap=bool(flags & 32),
        sync=sync,
        cancelled=any(p[2] == CANCEL for p in points),
        error=ERRORS[error],
        depth=depth,
        points=points,
    )


def extract(buf):
    """Retain a possible split magic. A bad CRC cannot desynchronize later frames."""
    while len(buf) >= 4:
        if buf.startswith(b"ERR "):
            if b"\n" not in buf and len(buf) < 128:
                break
            line = bytes(buf.partition(b"\n")[0]) + b"\n"
            if line.startswith(b"ERR halted "):
                raise ValueError("Sensor halted. Check the pad and reconnect.")
        if buf[:4] not in TAGS:
            del buf[:1]
            continue
        if len(buf) < SIZE:
            break
        frame = bytes(buf[:SIZE])
        if zlib.crc32(frame[:-4]) != int.from_bytes(frame[-4:], "little"):
            del buf[:1]
            yield None
        else:
            del buf[:SIZE]
            yield frame
