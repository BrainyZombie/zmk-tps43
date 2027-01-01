"""Exercise the linked Cortex-M application. All time, I2C and USB are simulated."""

import re
import struct
import sys
import zlib
from pathlib import Path

import unicorn as u
from elftools.elf.elffile import ELFFile
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
    UC_CPU_ARM_CORTEX_M4,
)

m = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB | u.UC_MODE_MCLASS)
m.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
m.mem_map(0, 0x100000)
m.mem_map(0x20000000, 0x40000)
with open("build/right/zephyr/zmk.elf", "rb") as stream:
    elf = ELFFile(stream)
    for s in elf.iter_segments():
        if s["p_type"] == "PT_LOAD" and s["p_filesz"]:
            m.mem_write(s["p_vaddr"], s.data())
    symbols = {
        s.name: s["st_value"] & ~1
        if s["st_info"]["type"] == "STT_FUNC"
        else s["st_value"]
        for s in elf.get_section_by_name(".symtab").iter_symbols()
    }


def hook(name, fn):
    def substitute(machine, addr, size, user):
        rc = fn(*(m.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)))
        m.reg_write(UC_ARM_REG_R0, (rc or 0) & 0xFFFFFFFF)
        m.reg_write(UC_ARM_REG_PC, m.reg_read(UC_ARM_REG_LR))

    m.hook_add(u.UC_HOOK_CODE, substitute, begin=symbols[name], end=symbols[name])


output = bytearray()
delays = []


def fifo(dev, buf, n):
    output.extend(m.mem_read(buf, n))
    return n


hook("cdc_acm_fifo_fill", fifo)
hook(
    "z_impl_k_sleep",
    lambda ms, *_: delays.append((ms, bytes(output))),
)
m.mem_map(0x40000000, 0x1000)
m.hook_add(
    u.UC_HOOK_CODE,
    lambda uc, *_: uc.emu_stop(),
    begin=symbols["sys_reboot"],
    end=symbols["sys_reboot"],
)


def execute(cmd, reply, magic=None):
    output.clear()
    delays.clear()
    m.mem_write(0x2003E000, b"lab4 " + cmd.encode() + b"\0")
    m.mem_write(0x4000051C, b"\xaa" * 8)
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_R0, 0x2003E000)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols["command"] | 1, 0x20000, count=100000)
    expected = reply + b" %08x\n" % zlib.crc32(reply)
    assert output == expected, output
    if magic is not None:
        assert delays == [(32768 // 4, expected)], delays
        assert (
            m.reg_read(UC_ARM_REG_PC) == symbols["sys_reboot"]
            and m.reg_read(UC_ARM_REG_R0) == 0
        )
        assert m.mem_read(0x4000051C, 8) == struct.pack("<I", magic) + b"\xaa" * 4
        assert not any(m.mem_read(symbols["running"], 4))
    else:
        assert m.reg_read(UC_ARM_REG_PC) == 0x20000 and not delays
        assert m.mem_read(0x4000051C, 8) == b"\xaa" * 8


execute("status", b"TPS43/4B6")
execute("bootloader extra", b"ERR command")
for state in [0, 1]:
    for cmd, magic, reply in [("bootloader", 87, b"UF2"), ("restart", 0, b"RESTART")]:
        for var in ("busy", "running"):
            m.mem_write(symbols[var], struct.pack("<I", state))
        execute(cmd, reply, magic)
        print(
            f"Linked ARM simulated busy={state} {cmd} -> {reply.decode()} + CRC, 250 ms, GPREGRET[0]={magic:#04x}, sys_reboot(WARM)"
        )

# Run the linked acquisition and ZMK dispatch. Supply deterministic registers and
# schedule the real sender separately, substituting only kernel and platform calls.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evidence import REFERENCE as TEST_TOUCH
from monitor import Timing
from settings import DEFAULT_PROFILE
from wire import SIZE, checked, decode

cfg = {
    k: int(v)
    for k, v in re.findall(
        r"^CONFIG_TPS43_(\w+)=(\d+)$",
        Path("build/right/zephyr/.config").read_text(),
        re.MULTILINE,
    )
}
assert m.mem_read(symbols["default_profile"], 13) == DEFAULT_PROFILE.encode()
print("Linked Kconfig defaults match the named host profile")


def put(name, n):
    m.mem_write(symbols[name], struct.pack("<I", n))


def call(name, *args):
    for reg, val in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args):
        m.reg_write(reg, val)
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols[name] | 1, 0x20000, count=2000000)
    assert m.reg_read(UC_ARM_REG_PC) == 0x20000, (name, hex(m.reg_read(UC_ARM_REG_PC)))


m.mem_map(0x40003000, 0x1000)
registers = {
    0: bytes.fromhex("003a000f0201a5"),
    15: bytes(2),
    0x57A: bytes.fromhex("000600320032005000a0053c0a01080a640000006c06"),
    0x669: bytes.fromhex("0c04080f0f040004001400000000"),
    0x632: b"\x09",
    0x596: b"\x0d\x09",
}
t = 0
seq = 0


scenario = None


def read(reg, ptr, n):
    if scenario is not None:
        return scenario.read(reg, ptr, n)
    return normal_read(reg, ptr, n)


def normal_read(reg, ptr, n):
    global seq, t
    if reg == 0 and n == 57:
        seq += 1
        t += 290
        if seq in [8, 9]:
            return -5
        if seq > 14:
            put("running", 0)
        data = bytearray(57)
        data[:7] = registers[0]
        data[12] = 9
        data[16] = 2 if seq == 7 else 8
        if seq == 10:
            data[0] = 1
        for slot, down, up in [(0, 2, 6), (2, 3, 12), (4, 3, 13)]:
            if down <= seq < up:
                data[17] += 1
                struct.pack_into(
                    ">HHHB", data, 22 + slot * 7, seq + slot * 130, 400, 1200, 5
                )
        data = bytes(data)
    else:
        base = next(
            base
            for base, values in registers.items()
            if base <= reg and reg + n <= base + len(values)
        )
        data = registers[base][reg - base : reg - base + n]
    assert len(data) == n
    m.mem_write(ptr, data)


updates = []


def write(reg, value, _):
    if scenario is not None:
        return scenario.write(reg, value)
    return normal_write(reg, value)


def normal_write(reg, value):
    if reg in (
        0x57B,
        0x57F,
        0x581,
        0x583,
        0x586,
        0x587,
        0x632,
        0x66B,
        0x66C,
        0x596,
        0x597,
    ):
        base = next(
            base
            for base, values in registers.items()
            if base <= reg < base + len(values)
        )
        values = bytearray(registers[base])
        values[reg - base] = value
        updates.append((reg, value))
        registers[base] = bytes(values)
        assert registers[0x596][0] > registers[0x596][1], "unsafe threshold ordering"
        return
    assert (reg, value) == (0xEEEE, 0)


def ticks(*_):
    m.reg_write(UC_ARM_REG_R1, 0)
    return t


for name in (
    "z_impl_k_mutex_init",
    "k_work_cancel_delayable_sync",
    "z_impl_k_mutex_lock",
    "z_impl_k_mutex_unlock",
    "z_impl_k_sem_give",
    "lab_radio_start",
    "lab_radio_stop",
    "bt_conn_unref",
    "z_impl_k_usleep",
    "wait_retry",
):
    hook(name, lambda *_: 0)
scheduled = []


def reschedule(work, _, deadline_low):
    # Zephyr encodes absolute ticks as -2 - ticks in k_timeout_t.
    deadline = (-2 - deadline_low) & 0xFFFFFFFF
    expected = (
        (t * 1_000_000 // 32768 + cfg["CONTACT_TIMEOUT_MS"] * 1000) * 32768 + 999999
    ) // 1000000
    assert deadline == expected, (deadline, expected)
    scheduled.append(work)


hook("k_work_reschedule", reschedule)
hook("bus_read", read)
hook("bus_write", write)
hook("z_impl_device_is_ready", lambda *_: 1)
hook("z_impl_k_uptime_ticks", ticks)
hook("bt_conn_ref", lambda c, *_: c)
hook("bt_conn_get_security", lambda *_: 2)
hook("bt_gatt_get_mtu", lambda *_: 185)
hook(
    "bt_conn_get_info",
    lambda _, ptr, d: m.mem_write(ptr + 20, struct.pack("<HH", 16, 16)),
)
hook("bt_gatt_is_subscribed", lambda *_: 1)
conn = 0x20035000
put("peer", conn)
for name in ("authorized", "enabled"):
    m.mem_write(symbols[name], b"\1")
sent = []


def notify(c, ptr, _):
    _, attr, data, n, callback, user = struct.unpack("<IIIH2xII", m.mem_read(ptr, 24))
    assert attr == symbols["attr_lab_svc"] + 40 and n == SIZE and c == conn
    assert callback & ~1 == symbols["completed"]
    sent.append((bytes(m.mem_read(data, n)), user))


hook("bt_gatt_notify_cb", notify)


def pause(*_):
    m.emu_stop()


hook("z_impl_k_sem_take", pause)


def drain():
    idx = len(sent)
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.emu_start(symbols["transmit"] | 1, 0x20000, count=2000000)
    for packet, user in sent[idx:]:
        call("completed", conn, user)
    return len(sent) - idx


for mode, policy in [(0, 0), (1, 0), (2, 0), (2, 1), (2, 2)]:
    seq = 0
    output.clear()
    sent.clear()
    call("clear_queue")
    put("running", 1)
    m.mem_write(symbols["policy"], bytes([policy]))
    m.mem_write(
        0x2003E000,
        struct.pack(
            "<I15B16s",
            42,
            mode,
            policy,
            2,
            1,
            *TEST_TOUCH[1:],
            50,
            80,
            160,
            10,
            1,
            bytes(16),
        ),
    )
    call("acquire", 0x2003E000)
    line, usb = bytes(output).split(b"\n", 1)
    assert checked(line + b"\n") == [
        "READY",
        "0000002a",
        "0608090d090f",
        "1",
        "3250a00a01",
        "2",
    ]
    assert len(usb) == (0 if mode == 1 else 13 * SIZE), len(usb)
    for _ in range(30):
        t += cfg["COALESCE_US"] * 32768 // 1000000 + 800
        if not drain():
            break
    assert len(sent) == (0 if not mode else (13 if not policy else 12)), len(sent)
    rows = {}
    tracker = Timing(TEST_TOUCH, ["usb", "ble", "compare"][mode], "simulated")
    for packet, src in [
        (usb[i : i + SIZE], "usb") for i in range(0, len(usb), SIZE)
    ] + [(p, "ble") for p, _ in sent]:
        r = decode(packet, src, 0, 42)
        r["ns"] = r["us"] * 1000 + (4000000 if src == "ble" else 0)
        tracker.add(r)
        if r["seq"] in rows:
            other = rows[r["seq"]]
            assert all(r[k] == other[k] for k in ("points", "us", "error", "cycle"))
        rows[r["seq"]] = r
    assert rows[6]["points"][0][2] == 3 and [p[1] for p in rows[6]["points"][1:]] == [
        2,
        3,
    ]
    assert [rows[i]["error"] for i in [7, 8, 9]] == ["palm", "read", "alignment"]
    assert rows[8]["retry_failed"] == 1 and rows[8]["retries"] == 1
    assert rows[10]["gap"] and rows[10]["points"][1][1] == 5 and not rows[13]["points"]
    assert rows[7]["cancelled"] and [e[1:3] for e in rows[7]["points"]] == [
        [2, 4],
        [3, 4],
    ]
    assert [e[1:3] for e in rows[10]["points"]] == [[4, 0], [5, 0]]
    if mode:
        assert tracker.totals["ble_cancel"] == 2
        assert rows[1]["sync"] and tracker.totals["ble_lost"] == 0
        assert tracker.totals["ble_partial"] == 2 and tracker.totals["ble_lift"] == 3
        assert tracker.spans["submit_to_callback_ms"]
    if mode == 2:
        assert tracker.totals["matched"] == len(sent)
        assert set(tracker.spans["ble_minus_usb_ms"]) == {4}
    print(
        "Simulated linked acquisition, ZMK event and transports",
        mode,
        policy,
        len(usb) // SIZE,
        len(sent),
    )


# Interrupt a backlog, then reconnect while fingers are down. A fresh subscription
# cannot forward held contacts or replay old queued motion.
def offer_usb(index):
    m.mem_write(0x2003E000, usb[(index - 1) * SIZE : index * SIZE])
    call("lab_radio_offer", 0x2003E000)


offer_usb(2)
call("left", conn, 19)
call("joined", conn, 0)
offer_usb(1)
assert not drain()
m.mem_write(symbols["authorized"], b"\x01")
offer_usb(2)
offer_usb(3)
offer_usb(7)
assert not drain()
offer_usb(13)
assert drain() == 1
assert decode(sent[-1][0], "ble", 0, 42)["sync"]
for _ in range(cfg["QUEUE_SIZE"] + 1):
    offer_usb(2)
assert not drain()
offer_usb(2)
assert not drain()
offer_usb(13)
assert drain() == 1
resync = decode(sent[-1][0], "ble", 0, 42)
assert resync["sync"] and resync["overflow"] == 1
print(
    "Linked disconnect, unauthorised peer, held contacts, queue overflow and fresh all-up sync passed"
)

# Run the actual adaptive sender through a USB pressure hint, a queue stall and recovery.
m.mem_write(symbols["policy"], b"\3")
call("clear_queue")
t += 1000
offer_usb(1)
assert drain() == 1
assert decode(sent[-1][0], "ble", 0, 42)["reason"] == 0
m.mem_write(0x2003E000, b"lab4 pressure\0")
call("command", 0x2003E000)
t += 1000
offer_usb(2)
assert drain() == 1
r = decode(sent[-1][0], "ble", 0, 42)
assert r["reason"] == 2 and r["switches"] == 1
offer_usb(4)
offer_usb(5)
t += cfg["MAX_BUDGET_US"] * 32768 // 1000000 + 500
assert drain() == 0
offer_usb(6)
assert drain() == 1
r = decode(sent[-1][0], "ble", 0, 42)
assert r["reason"] == 1 and r["expired"] == 1 and r["points"][0][2] == 3
t += cfg["RECOVERY_MS"] * 32768 // 1000 + 500
offer_usb(13)
assert drain() == 1
r = decode(sent[-1][0], "ble", 0, 42)
assert not r["reason"] and r["switches"] == 2
print(
    "Linked adaptive sender, receiver signal, stale motion, preserved lift and recovery passed"
)


# Exercise all five writes through acquisition, retaining the other IQS settings.
def schedule(values, touch=TEST_TOUCH):
    global seq
    seq = 0
    output.clear()
    updates.clear()
    put("running", 1)
    m.mem_write(
        0x2003E000,
        struct.pack("<I15B16s", 42, 0, 0, 2, 1, *touch[1:], *values, bytes(16)),
    )
    call("acquire", 0x2003E000)
    return checked(bytes(output).split(b"\n", 1)[0] + b"\n")


orig = registers[0x57A]
for invalid in [
    (0, 80, 250, 10, 1),
    (50, 80, 255, 10, 1),
    (50, 80, 250, 0, 1),
    (50, 80, 250, 10, 61),
]:
    assert schedule(invalid) == ["ERR", "sensor"] and not updates
v = (25, 65, 210, 35, 9)
assert schedule(v)[-2] == bytes(v).hex()
assert updates == list(zip((0x57F, 0x581, 0x583, 0x586, 0x587), v))
assert schedule(v)[-2] == bytes(v).hex() and not updates
assert schedule((50, 80, 160, 10, 1))[-2] == "3250a00a01"
assert registers[0x57A] == orig
print(
    "Linked Idle, LP1, LP2 intervals, dwell times, unchanged values and validation passed"
)

# Crossing the original 13/9 pair must never set touch below release.
idle = (50, 80, 160, 10, 1)
assert schedule(idle, [390, 6, 8, 9, 9, 7, 15])[2] == "06080909070f"
assert updates == [(0x597, 7), (0x596, 9)]
assert schedule(idle, [390, 6, 8, 9, 13, 11, 15])[2] == "0608090d0b0f"
assert updates == [(0x596, 13), (0x597, 11)]
assert schedule(idle, [390, 6, 8, 9, 13, 13, 15]) == ["ERR", "sensor"] and not updates
assert schedule(idle)[2] == "0608090d090f"
print(
    "Linked threshold ordering, independent release and invalid profile refusal passed"
)

# Send both commands through the linked parser. Capture the actual object handed
# to the acquisition thread before running the compiled profile against mock I2C.
requests = []
hook("z_impl_k_msgq_put", lambda _, ptr, n: requests.append(bytes(m.mem_read(ptr, 35))))
prefix = struct.pack("<IBB", 42, 0, 0)
token = bytes(range(16))
for verb, body in [
    ("preset", prefix + token),
    ("start", prefix + DEFAULT_PROFILE.encode() + token),
]:
    put("busy", 0)
    execute(verb + " " + body.hex()[:-2], b"ERR command")
    m.mem_write(0x2003E000, f"lab4 {verb} {body.hex()}".encode() + b"\0")
    call("command", 0x2003E000)
    assert requests[-1] == prefix + DEFAULT_PROFILE.encode() + token
assert len(requests) == 2
seq = 0
output.clear()
m.mem_write(0x2003E000, requests[0])
call("acquire", 0x2003E000)
assert checked(bytes(output).split(b"\n", 1)[0] + b"\n") == [
    "READY",
    "0000002a",
    DEFAULT_PROFILE.touch_bytes().hex(),
    str(DEFAULT_PROFILE.follow),
    DEFAULT_PROFILE.idle_bytes().hex(),
    str(DEFAULT_PROFILE.speed),
]
print(
    "Linked preset and explicit override produced the same request and verified readback"
)


# Fault injection into the real linked supervisor, without a running kernel.
# Step a pending deadline on a different emulated stack while TWIM is blocked.
class Scenario:
    def __init__(
        self, frames, *, missing=0, bad_id=False, legacy=False, reset_in_setup=False
    ):
        self.frames = iter(frames + ["stop"])
        self.missing = missing
        self.bad_id = bad_id
        self.legacy = legacy
        self.reset_writes = 0
        self.reset_in_setup = reset_in_setup
        self.bursts = 0
        self.probes = 0
        self.writes = []
        self.stall = False
        self.paused = False
        self.failed_close = False
        self.reset = False

    def read(self, reg, ptr, n):
        global t
        if reg == 0 and n == 7:
            self.probes += 1
            if self.missing:
                self.missing -= 1
                return -5
            if self.legacy == "persistent" and self.probes > 9:
                put("running", 0)
            if self.bad_id:
                if self.probes >= 5:
                    put("running", 0)
                return m.mem_write(ptr, bytes(7))
        if reg == 0x000F:
            if self.reset_in_setup and self.probes == 2:
                self.reset = True
            return m.mem_write(ptr, bytes([128 if self.reset else 0, 0]))
        if self.legacy and reg in (0x057A, 0x058E):
            return m.mem_write(
                ptr, (registers[0x57A][:20] if n == 22 else b"") + b"\xb8\x04"
            )
        if reg != 0 or n != 57:
            return normal_read(reg, ptr, n)
        self.bursts += 1
        state = next(self.frames)
        t += 260
        if state == "stop":
            put("running", 0)
        if state == "bus":
            return -5
        data = bytearray(57)
        data[:7] = registers[0]
        data[12] = 8
        if state == "reset":
            data[15] = 128
            self.reset = True
            self.failed_close = True
            # A reset lost the non-default LP2 setting.
            original = bytearray(registers[0x57A])
            original[9] = 150 if DEFAULT_PROFILE.lp2_ms != 150 else 160
            registers[0x57A] = bytes(original)
        if state == "palm":
            data[16] = 2
        if state == "stale":
            t += cfg["CONTACT_TIMEOUT_MS"] * 32768 // 1000 + 1
        if state == "health":
            data[15] = 0x78
        if state in ("a", "b", "stale", "health"):
            data[17] = 1
            struct.pack_into(
                ">HHHB",
                data,
                22,
                100 if state in ("a", "health") else 900,
                400,
                1200,
                4,
            )
        m.mem_write(ptr, bytes(data))

    def write(self, reg, value):
        if reg == 0xEEEE:
            if self.failed_close:
                self.failed_close = False
                return -5
            return 0
        self.writes.append((reg, value))
        if reg == 0x0431:
            assert value == 0x80 and self.reset
            self.reset = False
        elif reg == 0x0432:
            assert self.legacy and value == 2
            self.reset_writes += 1
            if self.legacy == "persistent":
                return -5
            self.legacy = False
            self.reset = True
        else:
            return normal_write(reg, value)


def stall_at_read(uc, *_):
    if scenario.stall and scenario.bursts == 1 and not scenario.paused:
        scenario.paused = True
        uc.emu_stop()


m.hook_add(
    u.UC_HOOK_CODE,
    stall_at_read,
    begin=symbols["sensor_read"],
    end=symbols["sensor_read"],
)


def replay(frames, stall=False, **kwargs):
    global scenario, t
    scenario = Scenario(frames, **kwargs)
    scenario.stall = stall
    output.clear()
    scheduled.clear()
    delays.clear()
    put("running", 1)
    m.mem_write(0x2003E000, requests[0])
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_R0, 0x2003E000)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols["acquire"] | 1, 0x20000, count=4000000)
    if stall:
        assert scenario.paused and scheduled
        saved = m.context_save()
        for elapsed in (cfg["CONTACT_TIMEOUT_MS"] * 32768 // 1000 + 2, 2):
            t += elapsed
            m.reg_write(UC_ARM_REG_SP, 0x20038000)
            m.reg_write(UC_ARM_REG_R0, scheduled[-1])
            m.reg_write(UC_ARM_REG_LR, 0x20001)
            m.emu_start(symbols["timeout"] | 1, 0x20000, count=200000)
            assert m.reg_read(UC_ARM_REG_PC) == 0x20000
        assert len(output.split(b"\n", 1)[1]) == 2 * SIZE
        m.context_restore(saved)
        m.emu_start(symbols["sensor_read"] | 1, 0x20000, count=4000000)
    assert m.reg_read(UC_ARM_REG_PC) == 0x20000
    if scenario.legacy == "persistent":
        assert not output and scenario.reset_writes == 1
        return []
    if scenario.bad_id:
        assert not output and not scenario.writes
        return []
    line, data = bytes(output).split(b"\n", 1)
    assert checked(line + b"\n")[0] == "READY" and len(data) % SIZE == 0
    rows = [decode(data[i : i + SIZE], "usb", 0, 42) for i in range(0, len(data), SIZE)]
    assert all(r["seq"] == i for i, r in enumerate(rows, 1))
    return rows


def phases(rows):
    return [(p[1], p[2]) for r in rows for p in r["points"]]


for stall in (False, True):
    rows = replay(["a", "b" if stall else "stale", "up"], stall=stall)
    assert (
        phases(rows) == [(1, 0), (1, 4), (2, 0), (2, 3)] and rows[1]["error"] == "stale"
    )
rows = replay(["a", "health", "palm", "palm", "b", "up"])
assert (
    phases(rows) == [(1, 0), (1, 2), (1, 4), (2, 0), (2, 3)]
    and rows[1]["health"] == 0x78
)
rows = replay(["a", "reset", "b", "up"])
assert (
    phases(rows) == [(1, 0), (1, 4), (2, 0), (2, 3)]
    and rows[1]["error"] == "reset"
    and rows[1]["bus"] == 1
)
assert scenario.writes == [(0x431, 128), (0x583, DEFAULT_PROFILE.lp2_ms)]
rows = replay(["a"] + ["bus"] * (cfg["MAX_FAULTS"] * 2) + ["b", "up"])
assert phases(rows) == [(1, 0), (1, 4), (2, 0), (2, 3)]
assert len(delays) > 0
rows = replay(["a", "up"], missing=24)
assert scenario.probes > 24 and phases(rows) == [(1, 0), (1, 3)]
rows = replay(["up"], reset_in_setup=True)
assert scenario.probes >= 7 and scenario.writes == [(0x431, 128)]
rows = replay(["up"], legacy=True)
assert scenario.writes == [(0x432, 2), (0x431, 128)]
replay([], bad_id=True)
replay([], legacy="persistent")
rows = replay(["a"] + ["palm"] * 100 + ["b", "up"])
assert phases(rows) == [(1, 0), (1, 4), (2, 0), (2, 3)]
rows = replay(["a", "bus", "bus", "a", "up"])
if cfg["MAX_FAULTS"] > 1:
    assert phases(rows) == [(1, 0), (1, 2), (1, 3)]
print(
    "100 palm samples cancelled once, a short bus gap retained identity, repeated stale setup reset only once"
)
print(
    "Linked watchdog during a stalled read, recovery, reset races, legacy mode and unknown identity passed"
)
