"""Drive the linked sensor sink and sender with a fake encrypted connection and clock."""

import struct

from arm import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
    VERSION,
    execute,
    hook,
    m,
    symbols,
)
from unicorn.arm_const import UC_ARM_REG_R3

interval = 12
latency, timeout = 0, 400
now = 1000000
mtu = 58
security = 2
subscribed = True
endpoint = 2
peer = 0x20038000
sample = peer + 512
sent = []
disconnect = []
busy = 0


def call(name, a=0, b=0, c=0, d=0):
    m.reg_write(UC_ARM_REG_R2, c)
    m.reg_write(UC_ARM_REG_R3, d)
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_R0, a)
    m.reg_write(UC_ARM_REG_R1, b)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols[name] | 1, 0x20000, count=200000)
    assert m.reg_read(UC_ARM_REG_PC) == 0x20000, name


def ticks(*args):
    m.reg_write(UC_ARM_REG_R1, 0)
    return now * 32768 // 1000000


def info(c, p, _):
    assert c in (peer, peer + 128)
    m.mem_write(p + 1, bytes([int(c == peer)]))
    m.mem_write(p + 20, struct.pack("<HHH", interval, latency, timeout))
    # 6B enables the extra PHY pointer in bt_conn_le_info for split BLE.
    m.mem_write(p + (32 if VERSION.endswith("6BR") else 28), b"\x02")


def notify(c, p, _):
    global busy
    assert c == peer and security >= 2 and subscribed and endpoint == 2
    _, attr, data, n, cb, generation = struct.unpack("<IIIH2xII", m.mem_read(p, 24))
    assert (
        n + 3 <= mtu
        and attr == symbols["attr_apple02_touch"] + 8 * 20
        and (cb & ~1) == symbols["completed"]
    )
    if busy:
        busy -= 1
        return -12
    sent.append((bytes(m.mem_read(data, n)), generation))


hook("z_impl_k_uptime_ticks", ticks)
hook("zmk_ble_active_profile_conn", lambda *_: peer)
hook("bt_conn_ref", lambda c, *_: c)
hook("bt_conn_unref", lambda *_: 0)
hook("bt_conn_get_info", info)
hook("bt_conn_get_security", lambda *_: security)
hook("bt_gatt_get_mtu", lambda *_: mtu)
hook("bt_gatt_is_subscribed", lambda *_: subscribed)
hook("bt_conn_disconnect", lambda c, r, _: disconnect.append((c, r)))
hook(
    "zmk_endpoint_get_selected",
    lambda p, *_: m.mem_write(p, struct.pack("<II", endpoint, 0)),
)
hook("zmk_ble_active_profile_index", lambda *_: 0)
hook("zmk_ble_active_profile_is_open", lambda *_: 0)
hook("bt_gatt_notify_cb", notify)
hook("k_work_submit", lambda *_: 0)
hook("later", lambda *_: 0)


def publish(*phases, error=0, measurements=None, positions=None):
    global now
    now += 8000
    data = bytearray(112)
    struct.pack_into("<QB3xI", data, 0, now - 50, error, len(phases))
    for slot, phase in enumerate(phases):
        strength, area = measurements[slot] if measurements else (100, 4)
        x, y = positions[slot] if positions else (512, 512)
        struct.pack_into(
            "<IHHHBBB",
            data,
            16 + slot * 16,
            slot + 1,
            x,
            y,
            strength,
            area,
            slot,
            phase,
        )
    m.mem_write(sample, bytes(data))
    call("publish", 0, sample)


def pump(t=0):
    global now
    now += t
    before = len(sent)
    call("pump")
    if len(sent) > before:
        call("completed", peer, sent[-1][1])
        return sent[-1][0]


call("output_arm", 0)
pump()
publish()
assert not pump()
call("output_arm", 1)
pump()
publish()
assert not pump()
mtu = 247
security = 1
pump()
publish()
assert not pump()
security = 2
subscribed = False
pump()
publish()
assert not pump()
subscribed = True
pump()
publish(2)
assert not pump() and not sent
publish()
assert len(pump()) == 11
publish(0, 0, measurements=[(580, 1), (2268, 4)])
busy = 1
assert not pump()
down = pump(2000)
assert down[14] >> 5 == down[23] >> 5 == 3
assert int.from_bytes(down[8:11], "little") >> 3 == (now - 2000 - 50) // 1000
assert not pump()  # no fabricated landing or duplicate after retry
assert len(down) == 29 and down[14] >> 5 == 3
assert down[15:19] == bytes([85, 76, 10, 28]) and down[24:28] == bytes(
    [101, 88, 18, 36]
)
publish(2, 2, measurements=[(940, 5), (65535, 255)])
held = pump()
assert held[15:19] == bytes([98, 85, 16, 30]) and held[24:28] == bytes(
    [124, 104, 28, 49]
)
assert held[19] == down[19] and held[28] == down[28] and held[0] == 0
publish(3, 1)
mixed = pump()
assert mixed[15:19] == bytes(4) and mixed[24:28] == bytes([91, 80, 13, 26])
print("Linked per-finger shape, HOLD updates, saturation, IDs and partial lift passed")
assert mixed[14] >> 5 == 7 and mixed[23] >> 5 == 4 and mixed[28] == down[28]
publish(4, error=11)
assert not pump() and disconnect == [(peer, 19)]
pump()
publish(2)
assert not pump()
publish()
assert len(pump()) == 11
publish(0)
publish(3)  # lift already waiting when the down is sent
one = pump()
assert one[19] != down[19] and one[14] >> 5 == 3
lift = pump()
assert lift[14] >> 5 == 7 and lift[19] == one[19]
assert not pump(8000)
assert pump(2000)[14] >> 5 == 7
assert pump()[14] >> 5 == 0
assert len(pump(10000)) == 11
publish(0)
first = pump()
assert first[14] >> 5 == 3
publish(1, 0)
second = pump()
assert second[14] >> 5 == 4 and second[19] == first[19] and second[23] >> 5 == 3
assert second[28] != first[19] and not pump()
endpoint = 1
assert not pump() and len(disconnect) == 2
endpoint = 2
pump()
publish(2)
assert not pump()
publish()
assert len(pump()) == 11
publish(0)
assert not pump(51000)
pump()
publish()
assert len(pump()) == 11
publish(0)
assert pump()[14] >> 5 == 3
for _ in range(33):
    publish(3)
assert not pump() and len(disconnect) == 3
print(
    "Linked ARM simulated gates, MTU, retry, partial lift, CANCEL disconnect, re-sync, end tail, endpoint switch, stale and overflow passed"
)

pump()
publish()
assert len(pump()) == 11
publish(0)
busy = 1
assert not pump()
publish(4, error=11)
assert not pump() and len(disconnect) == 3  # no contact exposed

pump()
publish()
assert len(pump()) == 11
assert not pump()
print(
    "Linked direct state 3, stable IDs, retries, one-scan tap, staggered landing and pre-send cancellation passed"
)


def coords(report):
    def signed(v):
        return ((v & 8191) ^ 4096) - 4096

    result = []
    for offset in range(11, len(report), 9):
        word = int.from_bytes(report[offset : offset + 4], "little")
        result.append((signed(word), signed(word >> 13)))
    return result


corners = [(0, 0), (1024, 1024), (512, 512)]
expected = [(1219, -1180), (-963, 1071), (128, -55)]
publish(0, 0, 0, positions=corners)
assert coords(pump()) == expected
assert not pump()
publish(3, 3, 3, positions=corners)
assert coords(pump()) == expected
print("Linked 43 x 40 mm centered corners, midpoint, direct down and lift passed")

if VERSION.startswith("TPS43/6"):
    from arm import output

    from link_watch import decoded, fields

    def metrics():
        # Execute the real CDC handler with an independently reconstructed reply.
        from zlib import crc32

        output.clear()
        m.mem_write(0x2003E000, b"e5 metrics\0")
        call("tps43_command", 0x2003E000)
        body, crc = output.rstrip().rsplit(b" ", 1)
        assert crc == b"%08x" % crc32(body)
        return fields(body.decode())

    now = 4000000
    interval = 24
    mtu = 23
    call("link_connected", peer)
    mtu = 247
    call("link_mtu", peer, 527, mtu)
    now += 5000000
    interval = 6
    call("link_updated", peer, 6, 0, 400)
    interval = 24
    call("link_disconnected", peer, 19)
    call("link_connected", peer)
    execute(
        "link 0",
        b"seq=5 session=2 up=9000 kind=1 interval=24 latency=0 timeout=400 mtu=247 reason=0",
    )
    execute(
        "link 1",
        b"seq=4 session=1 up=9000 kind=4 interval=0 latency=0 timeout=0 mtu=0 reason=19",
    )
    execute(
        "link 2",
        b"seq=3 session=1 up=9000 kind=2 interval=6 latency=0 timeout=400 mtu=247 reason=0",
    )
    execute(
        "link 3",
        b"seq=2 session=1 up=4000 kind=3 interval=24 latency=0 timeout=400 mtu=527 reason=0",
    )
    execute(
        "link 4",
        b"seq=1 session=1 up=4000 kind=1 interval=24 latency=0 timeout=400 mtu=23 reason=0",
    )
    setup, _, exchange = decoded(
        [
            {"session": 0, "kind": 3, "mtu": 23},
            {"session": 1, "kind": 1, "mtu": 23},
            {"session": 1, "kind": 3, "mtu": 527},
        ]
    )
    assert setup["session"] == 1 and setup["mtu"] == 23
    assert exchange["peer_rx"] == 527 and exchange["mtu"] == 247
    execute("link 10", b"ERR command")
    if VERSION.endswith("6BR"):
        split = peer + 128
        call("link_connected", split)
        call("link_disconnected", split, 8)
        execute(
            "half 0",
            b"seq=2 session=1 up=9000 kind=4 interval=0 latency=0 timeout=0 mtu=0 reason=8",
        )
        epoch = bytes(m.mem_read(symbols["epoch"], 4))
        call("reset_session", split, 8)
        assert m.mem_read(symbols["epoch"], 4) == epoch
        call("reset_session", peer, 8)
        assert m.mem_read(symbols["epoch"], 4) != epoch
        print("Split history and disconnect isolated from Mac touch session")
    latency, timeout = 3, 401
    interval = 9
    for _ in range(20):
        call("link_updated", peer, 9, 3, 401)
    execute(
        "link f",
        b"seq=10 session=2 up=9000 kind=2 interval=9 latency=3 timeout=401 mtu=247 reason=0",
    )
    print(
        "Linked CDC simulated initial link, MTU, delayed parameters, disconnect, reconnect and ring wrap passed"
    )
    latency, timeout = 0, 400
    for interval, budget in [
        (6, 15000),
        (9, 15000),
        (12, 15000),
        (16, 20000),
        (40, 30000),
    ]:
        pump()
        d = metrics()
        assert (d["budget"], d["latency"], d["timeout"]) == (budget, 0, 400)
    interval = 6
    call("output_arm", 1)
    pump()
    pump()
    publish()
    assert len(pump()) == 11
    publish(0)
    assert pump(16000)[14] >> 5 == 3  # priority over motion budget
    publish(1)
    assert pump(11000)
    publish(1)
    assert not pump(16000)
    publish(1)
    publish(1)
    assert pump()
    publish(3)
    assert not pump(51000)
    d = metrics()
    assert d["replaced"] == d["late"] == d["stale"] == 1, d
    assert d["frames"] == 4 and d["over10"] == 2 and d["over15"] == 1
    assert 16000 <= d["max_us"] <= 16100
    print(
        "Linked 7.5/11.25/15/20/50 ms intervals, 15–30 ms budget, age bins, coalescing, late motion, protected down and stale lift passed"
    )

if VERSION.endswith("6BR"):
    # Stub only the kernel enqueue. Run actual bitmap parsing, admission and lost-link releases.
    events = []
    q = symbols["peripheral_event_msgq"]
    slot = symbols["peripherals"]
    m.mem_write(slot, struct.pack("<II", 2, split))
    assert struct.unpack("<I", m.mem_read(q + 12, 4))[0] == 96

    def enqueue(queue, item, timeout):
        assert queue == q and timeout == 0
        source, kind, position, pressed = m.mem_read(item, 4)
        assert source == kind == 0
        used = struct.unpack("<I", m.mem_read(q + 32, 4))[0]
        assert used < 96
        m.mem_write(q + 32, struct.pack("<I", used + 1))
        events.append((position, pressed))

    hook("z_impl_k_msgq_put", enqueue)
    positions = [*range(6), *range(12, 18), *range(24, 30), 36, 37, 38]
    m.mem_write(sample, sum(1 << p for p in positions).to_bytes(16, "little"))
    security = 1
    call("split_central_notify_func", split, 0, sample, 16)
    security = 2
    call("split_central_notify_func", split, 0, sample, 15)
    call("split_central_notify_func", peer, 0, sample, 16)
    assert not events
    m.mem_write(q + 32, struct.pack("<I", 54))
    call("split_central_notify_func", split, 0, sample, 16)
    assert events == [(p, 1) for p in positions]
    call("release_peripheral_slot", 0)
    assert events[21:] == [(p, 0) for p in positions]
    assert struct.unpack("<I", m.mem_read(q + 32, 4))[0] == 96
    print(
        "Linked split ignored insecure, malformed and host packets. All 21 lost-link releases fit under pressure."
    )
