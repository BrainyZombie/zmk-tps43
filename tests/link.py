"""Drive the linked sensor sink and sender with a fake encrypted connection and clock."""

import struct

from arm import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
    delays,
    execute,
    hook,
    m,
    symbols,
)
from image_config import DAILY, VARIANT
from unicorn.arm_const import UC_ARM_REG_R3

interval = 12
latency, timeout = 0, 400
now = 1000000
mtu = 58
security = 2
subscribed = True
open_profile = False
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
    m.mem_write(p + 32, b"\x02")


hog_results = []


def notify(c, p, _):
    global busy
    if hog_results:
        assert (c, p) == (peer, sample)
        return hog_results.pop(0)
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
hook("zmk_ble_active_profile_is_open", lambda *_: open_profile)
hook("bt_gatt_notify_cb", notify)
hook("k_work_submit", lambda *_: 0)
hook("later", lambda *_: 0)


def publish(*phases, error=0, measurements=None, positions=None):
    global now
    now += 8000
    data = bytearray(96)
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
    call("publish", sample)


def pump(t=0):
    global now
    now += t
    before = len(sent)
    call("pump")
    if len(sent) > before:
        call("completed", peer, sent[-1][1])
        return sent[-1][0]


# The keyboard and consumer queue shares this bounded retry path.
for errors, sleeps, teardown in [
    ([-12, -11, 0], 2, False),
    ([-1], 0, False),
    ([-12] * 5, 4, True),
]:
    hog_results[:] = errors
    delays.clear()
    call("notify_with_retry", peer, sample)
    assert not hog_results and len(delays) == sleeps
    assert m.reg_read(UC_ARM_REG_R0) == errors[-1] & 0xFFFFFFFF
    assert disconnect == ([(peer, 19)] if teardown else [])
    disconnect.clear()
print("Linked keyboard and consumer retry, error propagation and exhaustion passed")

# Boot without any arm command. USB stays silent, BLE must be paired,
# encrypted, subscribed and large enough, and needs a new empty scan.
endpoint = 1
mtu = 247
pump()
publish()
assert not pump() and not m.mem_read(symbols["stats"], 1)[0]
endpoint = 2
open_profile = True
pump()
publish()
assert not pump()
open_profile = False
mtu = 58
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
assert m.mem_read(symbols["stats"], 1)[0]
if not DAILY:
    if VARIANT == "press1":
        execute("pressure-start", b"DISARM FIRST")
        execute("pressure", b"DISARM FIRST")
    else:
        execute("pressure-start", b"ERR command")
    execute("disarm", b"DISARM")
    for endpoint in (1, 2):
        pump()
        publish()
        assert not pump() and not m.mem_read(symbols["stats"], 1)[0]
    if VARIANT == "press1":
        execute("pressure", b"EXPIRED")
        execute("pressure-start", b"P")
        batch = bytearray()
        for seq, phases in enumerate([(0,), (2,), (3, 0), (1, 0), (3,), (), (), ()]):
            error = 5 if seq == 6 else 0
            publish(*phases, error=error, measurements=[(2345, 3), (65535, 7)])
            active = [slot + 1 for slot, phase in enumerate(phases) if phase < 3]
            values = (0, 0, 0, 0, 0)
            if len(active) == 1:
                ident = active[0]
                values = (
                    ident,
                    512,
                    512,
                    2345 if ident == 1 else 65535,
                    3 if ident == 1 else 7,
                )
            batch.extend(
                struct.pack(
                    "<IIIHHHBB", seq, now - 50, *values, len(active) | error << 3
                )
            )
        execute("pressure", b"P" + batch.hex().encode())
        execute("pressure", b"P")
        for _ in range(33):
            publish()
        batch = b"".join(
            struct.pack("<II12x", i, now - 50 - (40 - i) * 8000) for i in range(9, 17)
        )
        execute("pressure", b"P" + batch.hex().encode())
        for _ in range(128):
            publish()
        execute("pressure", b"EXPIRED")
        execute("pressure-start", b"P")
        execute("bootloader", b"UF2", 0x57)
        execute("restart", b"RESTART", 0)
        print("Linked disarmed pressure batches, overflow, expiry and recovery passed")
    execute("arm", b"ARM requested")
    pump()
    publish()
    assert len(pump()) == 11
print("Automatic BLE touch, USB silence, profile gate and held finger passed")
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

split = peer + 128
if not DAILY:
    call("split_security_changed", split, 2)
    call("split_disconnected", peer, 19)
    assert m.mem_read(symbols["split_security"], 4) == struct.pack("<I", 2)
    execute("permit 0102030405c0", b"DENIED")
    call("split_disconnected", split, 8)
    assert m.mem_read(symbols["split_security"], 4) == bytes(4)
epoch = bytes(m.mem_read(symbols["epoch"], 4))
call("reset_session", split, 8)
assert m.mem_read(symbols["epoch"], 4) == epoch
call("reset_session", peer, 8)
assert m.mem_read(symbols["epoch"], 4) != epoch
print("Split security and disconnect isolated from host touch session")

for interval, budget in [
    (6, 15000),
    (9, 15000),
    (12, 15000),
    (16, 20000),
    (40, 30000),
]:
    pump()
    assert struct.unpack("<I", m.mem_read(symbols["budget"], 4))[0] == budget
interval = 6
if not DAILY:
    execute("arm", b"ARM requested")
    execute("usb", b"DISARM FIRST")
    execute("ble", b"DISARM FIRST")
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
publish(1, positions=[(0, 0)])
publish(1, positions=[(1024, 1024)])
assert coords(pump()) == [expected[1]]
assert not pump()
publish(3)
before = len(disconnect)
assert not pump(51000) and len(disconnect) == before + 1
assert not pump()  # stale lift invalidated the session
print(
    "Linked 15–30 ms budget, protected down, late motion, coalescing and stale lift passed"
)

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

# Same linked sensor sink, real USB descriptors, simultaneous subscribed Mac.
# Exercise the nrfx boundary with explicit IN completions and a retained buffer.
import usb_host

usb_host.enumerate_usb()
packets = []
in_flight = None
usb_errors = []


def write_usb(ep, buf, n):
    global in_flight
    assert ep == 0x82 and 12 <= n <= 57 and in_flight is None
    if usb_errors:
        return usb_errors.pop(0)
    m.mem_write(m.reg_read(UC_ARM_REG_R3), struct.pack("<I", n))
    in_flight = buf
    packets.append(bytes(m.mem_read(buf, n)))


def complete_usb():
    global in_flight
    raw = packets[-1]
    assert bytes(m.mem_read(in_flight, len(raw))) == raw
    in_flight = None
    call("pad_complete", 0x82, 2)


def wired(t=0, complete=True):
    before = len(packets)
    assert not pump(t)
    if len(packets) > before:
        if complete:
            complete_usb()
        raw = packets[-1]
        assert raw[:7] == b"\x02" + bytes(6)
        return raw[1:]


hook("usb_write", write_usb)
endpoint = 1
ble_count = len(sent)
teardowns = len(disconnect)
usb_host.bus(3)
wired()
publish()
assert not wired()
assert usb_host.request(1, 0x3D9)[1:9] == bytes.fromhex("98 3a 00 00 28 23 00 00")
assert not wired()
publish(2)
assert not wired()
publish()
assert len(wired()) == 11
publish(0, positions=[(512, 512)])
start = wired(complete=False)
assert coords(start) == [(128, -55)] and start[14] >> 5 == 3
publish(1, 0)
assert not wired()
complete_usb()
second = wired()
assert second[19] == start[19] and second[14] >> 5 == 4 and second[23] >> 5 == 3
publish(1, 1, 0, 0)
assert len(wired()) == 47
publish(1, 3, 1, 1, 0)
usb_errors.append(-11)
assert not wired()
five = wired(2000)
assert len(five) == 56 and five[23] >> 5 == 7 and five[50] >> 5 == 3
# A BLE outage cannot cancel a USB gesture or require BLE to continue.
call("reset_session", peer, 8)
security = 0
subscribed = False
publish(3, 3, 3, 3, 3)  # invalid repeated lift for slot 1 cancels without a tap
assert not wired()
clear = wired()
assert len(clear) == 56 and all(not (b & 0xFC) for b in clear[14::9])
assert len(wired()) == 11
publish()
assert len(wired()) == 11
publish(0)
assert wired()[14] >> 5 == 3
publish(3)
assert wired()[14] >> 5 == 7
assert wired(10000)[14] >> 5 == 7
assert not (wired()[14] & 0xFC)
assert len(wired(10000)) == 11
print(
    "USB shared encoder, staggered landing, DMA ownership, five records, retries and normal lift tail passed"
)

publish(0)
assert wired()[14] >> 5 == 3
usb_host.bus(5)
assert not wired()
publish(2)
assert not wired()
usb_host.bus(6)
assert not (wired()[14] & 0xFC)
assert len(wired()) == 11
publish(2)
assert not wired()
publish()
assert len(wired()) == 11
publish(0)
assert wired()[14] >> 5 == 3
if not DAILY:
    execute("disarm", b"DISARM")
    assert not wired()
    assert not (wired()[14] & 0xFC)
    assert len(wired()) == 11
    publish()
    assert not wired()
    execute("arm-usb", b"ARM requested")
    wired()
    publish()
    assert len(wired()) == 11
    publish(0)
    assert wired()[14] >> 5 == 3
publish(3)
assert not wired(51000)
assert not (wired()[14] & 0xFC)
assert len(wired()) == 11
publish()
assert len(wired()) == 11
publish(0)
assert wired()[14] >> 5 == 3
usb_host.bus(4)
assert not wired()
usb_host.bus(3)
assert not wired()
publish()
assert not wired()
usb_host.request(1, 0x302)
assert not wired()
publish(2)
assert not wired()
publish()
assert len(wired()) == 11
assert len(sent) == ble_count and len(disconnect) == teardowns
print(
    "USB suspend, resume, stale lift, cable loss and fresh clear without BLE notifications passed"
)

security, subscribed = 2, True
publish(0)
assert wired()[14] >> 5 == 3
endpoint = 2
assert not wired()
assert not (wired()[14] & 0xFC)
assert len(wired()) == 11
count = len(packets)
publish(2)
assert not pump()
publish()
assert len(pump()) == 11
publish(0)
assert pump()[14] >> 5 == 3
usb_host.bus(5)
usb_host.bus(6)
publish(1)
assert pump()[14] >> 5 == 4 and len(packets) == count
endpoint = 1
assert not wired() and len(disconnect) == teardowns + 1
wired()
publish(2)
assert not wired()
publish()
assert len(wired()) == 11
print(
    "USB to BLE and back with live contacts, no cross-route motion, split isolated and fresh clear passed"
)
