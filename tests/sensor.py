"""Simulate the actual sensor thread, with bounded register reads and delayed work."""

import re
import struct
from pathlib import Path

from arm import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_SP,
    delays,
    hook,
    m,
    symbols,
    u,
)

cfg = {
    k: int(v)
    for k, v in re.findall(
        r"^CONFIG_TPS43_(\w+)=(\d+)$",
        Path("build/right/zephyr/.config").read_text(),
        re.MULTILINE,
    )
}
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

# Verified profile after initial setup.
registers[0x57A] = bytes.fromhex("000600320032009600fa053c3c0c080a640000006c06")


def normal_read(reg, ptr, n):
    base = next(
        base
        for base, values in registers.items()
        if base <= reg and reg + n <= base + len(values)
    )
    m.mem_write(ptr, registers[base][reg - base : reg - base + n])


updates = []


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
    "bus_init",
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

hook("bus_read", lambda *args: scenario.read(*args))
hook("bus_write", lambda a, b, c: scenario.write(a, b))
hook("z_impl_k_uptime_ticks", ticks)
hook("running", lambda *_: int(not scenario.done))


def capture(_, ptr, __):
    b = m.mem_read(ptr, 112)
    points = [
        (i, struct.unpack_from("<I", b, 16 + 16 * i)[0], b[28 + 16 * i])
        for i in range(b[12])
    ]
    rows.append(
        {
            "points": points,
            "error": {3: "reset", 11: "stale"}.get(b[8]),
            "health": b[9],
            "bus": b[105],
        }
    )


hook("publish", capture)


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
                self.done = True
            if self.bad_id:
                if self.probes >= 5:
                    self.done = True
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
            self.done = True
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
            original[9] = 150 if cfg["LP2_MS"] != 150 else 160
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
    scenario.done = False
    global rows
    rows = []
    scheduled.clear()
    delays.clear()
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols["sample_thread"] | 1, 0x20000, count=4000000)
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
        assert len(rows) == 2
        m.context_restore(saved)
        m.emu_start(symbols["sensor_read"] | 1, 0x20000, count=4000000)
    assert m.reg_read(UC_ARM_REG_PC) == 0x20000
    if scenario.legacy == "persistent":
        assert not rows and scenario.reset_writes == 1
        return []
    if scenario.bad_id:
        assert not rows and not scenario.writes
        return []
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
assert scenario.writes == [(0x431, 128), (0x583, cfg["LP2_MS"])]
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
