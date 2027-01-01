"""Drive the linked sensor sink and sender with a fake encrypted connection and clock."""

import struct

from arm import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_SP,
    hook,
    m,
    symbols,
)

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


def call(name, a=0, b=0):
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
    assert c == peer
    m.mem_write(p + 20, struct.pack("<H", 12))
    m.mem_write(p + 28, b"\x02")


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
approach = pump(2000)
assert approach[14] >> 5 == 1 and approach[23] >> 5 == 1
busy = 1
assert not pump()
down = pump(2000)


def stamp(report):
    return int.from_bytes(report[8:11], "little") >> 3


assert stamp(down) > stamp(approach)
assert down[15:20] == approach[15:20] and down[24:29] == approach[24:29]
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
one = pump()
assert one[19] != down[19] and one[14] >> 5 == 1
publish(3)
make = pump()
assert make[14] >> 5 == 3 and make[19] == one[19] and stamp(make) > stamp(one)
assert pump()[14] >> 5 == 7
assert not pump(8000)
assert pump(2000)[14] >> 5 == 7
assert pump()[14] >> 5 == 0
assert len(pump(10000)) == 11
publish(0)
assert pump()[14] >> 5 == 1
first = pump()
assert first[14] >> 5 == 3
publish(1, 0)
join = pump()
assert join[14] >> 5 == 4 and join[19] == first[19] and join[23] >> 5 == 1
second = pump()
assert second[14] >> 5 == 4 and second[19] == first[19] and second[23] >> 5 == 3
assert second[28] == join[28] and stamp(first) < stamp(join) < stamp(second)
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
assert pump()[14] >> 5 == 1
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
assert pump()[14] >> 5 == 1
publish(4, error=11)
assert not pump() and len(disconnect) == 4
pump()
publish()
assert len(pump()) == 11
assert not pump()
print(
    "Linked state 1 then 3, stable IDs, retries, one-scan tap, staggered landing and interstage cancellation passed"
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
assert coords(pump()) == expected
publish(3, 3, 3, positions=corners)
assert coords(pump()) == expected
print("Linked 43 x 40 mm centered corners, midpoint, approach, down and lift passed")
