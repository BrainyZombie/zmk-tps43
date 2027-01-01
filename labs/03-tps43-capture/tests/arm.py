"""Exercise the linked Cortex-M application. All time, I2C and USB are simulated."""

import struct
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
with open("build/right/zephyr/zephyr.elf", "rb") as stream:
    elf = ELFFile(stream)
    for s in elf.iter_segments():
        if s["p_type"] == "PT_LOAD" and s["p_filesz"]:
            m.mem_write(s["p_vaddr"], s.data())
    symbols = {
        s.name: s["st_value"] & ~1
        for s in elf.get_section_by_name(".symtab").iter_symbols()
    }


def hook(name, fn):
    def substitute(machine, addr, size, user):
        rc = fn(*(m.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)))
        m.reg_write(UC_ARM_REG_R0, (rc or 0) & 0xFFFFFFFF)
        m.reg_write(UC_ARM_REG_PC, m.reg_read(UC_ARM_REG_LR))

    m.hook_add(u.UC_HOOK_CODE, substitute, begin=symbols[name], end=symbols[name])


def execute(cmd):
    output.clear()
    writes.clear()
    m.mem_write(0x2003E000, cmd.encode() + b"\0")
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_R0, 0x2003E000)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols["command"] | 1, 0x20000, count=100000000)
    assert m.reg_read(UC_ARM_REG_PC) == 0x20000
    return bytes(output)


def report(n):
    r = bytearray(45)
    r[0] = 16
    # Three contacts arrive independently. First lifts, remaining slots persist.
    slots = (
        ([0] if 10 <= n < 90 else [])
        + ([2] if 30 <= n < 130 else [])
        + ([4] if 50 <= n < 150 else [])
    )
    if 170 <= n < 190:
        slots = [0, 1, 2, 3, 4]
    if 210 <= n < 230:
        slots = [3]
    r[5] = len(slots)
    for i in slots:
        x = 200 + i * 320 + (n if n < 200 and i != 2 else 0)
        struct.pack_into(">HHHB", r, 10 + i * 7, x, 100 + i * 256, 400 + i, 3 + i)
    if n == 80:
        r[4] = 8
    if n == 85:
        r[5] = 0
    if n == 190:
        r[4] = 4
    return bytes(r)


def read(reg, ptr, n):
    global us, seq
    us += 4500
    if reg == 0 and n == 57:
        seq += 1
        if seq == 40:
            return -5
        if seq == 145:
            us += 36000
        data = registers[0] + bytes(5) + report(seq)
        if seq == 87:
            data = data[1:] + b"\0"
    else:
        data = registers[reg][:n]
    assert len(data) == n
    m.mem_write(ptr, data)


def write(reg, val, _):
    global us
    us += 400
    if (reg, val) in {
        (0x57B, 6),
        (0x66B, 5),
        (0x632, 9),
        (0x596, 18),
        (0x597, 14),
        (0x66C, 26),
    }:
        base = {
            0x57B: 0x57A,
            0x66B: 0x669,
            0x632: 0x632,
            0x596: 0x596,
            0x597: 0x596,
            0x66C: 0x669,
        }[reg]
        buf = bytearray(registers[base])
        buf[reg - base] = val
        registers[base] = bytes(buf)
        registers[reg] = bytes([val]) if reg != base else registers[base]
        writes.append((reg, val))
        return
    assert (reg, val) in [
        (0xEEEE, 0),
        (0x431, 128),
        (0x432, 2),
        (0x58E, 0x78),
        (0x58F, 4),
        (0x676, 0),
    ]
    writes.append((reg, val))
    if seq == 140:
        return -5


def delay(t, *args):
    global us
    us += t


output = bytearray()
writes = []
us = seq = 0
registers = {
    0: bytes.fromhex("003a000f0201a5"),
    0x57A: struct.pack(">5H", 16, 20, 40, 80, 160) + bytes(10) + b"\x6c\x00",
    0x669: bytes.fromhex("000500000008000700000000000d"),
    15: b"\x80\x00",
}
hook("bus_read", read)
hook("bus_write", write)
hook("connected", lambda *_: 1)
hook("z_impl_device_is_ready", lambda *_: 1)
hook(
    "sys_clock_cycle_get_32",
    lambda *_: (us * 32768 // 1000000 + 0xFFFF0000) & 0xFFFFFFFF,
)
hook("z_impl_k_usleep", delay)
hook("wait_retry", lambda *_: delay(220))
hook(
    next(n for n in symbols if n.startswith("k_msleep")), lambda t, *_: delay(t * 1000)
)
hook("cdc_acm_poll_out", lambda _, c, d: output.append(c))
assert execute("lab3 status").startswith(b"TPS43/6 ")
assert execute("lab3 probe").startswith(b"P 0 0 ") and writes == [(0xEEEE, 0)] * 4
good = registers[0]
registers[0] = bytes(7)
assert execute("lab3 run8").startswith(b"P -") and not writes
assert execute("lab3 sensor-reset").startswith(b"P -") and not writes
registers[0] = good
assert (
    execute("lab3 sensor-reset").startswith(b"P 0 ") and writes.count((0x432, 2)) == 1
)
registers[0x58E] = bytes.fromhex("b805")
assert (
    execute("lab3 stream").startswith(b"P 0 ")
    and (0x58E, 0x78) in writes
    and (0x58F, 4) in writes
)
registers[0x675] = bytes.fromhex("0010")
assert execute("lab3 pointer-zero").startswith(b"P -") and not (0x676, 0) in writes
registers[0x675] = bytes.fromhex("000d")
assert execute("lab3 pointer-zero").startswith(b"P 0 ") and (0x676, 0) in writes
trace = execute("lab3 run16")
assert writes.count((0x431, 128)) == 1
assert trace.splitlines()[-1].split()[2] == b"complete"
Path("build/simulated.wire").write_bytes(trace)
print(
    "Simulated Cortex-M4 command, identity gate, retries, clock wrap, CRC transport and tracking:",
    seq,
    "attempts",
)

hook("cdc_acm_poll_in", lambda *_: -1)
seq = 0
lines = execute("lab3 live").splitlines()
assert lines[0].startswith(b"P 0 ") and 100 < len(lines) < 200
assert lines[1].startswith(b"L 0 ") and b" 2,2,2," in lines[90]
Path("build/live-simulated.wire").write_bytes(b"\n".join(lines) + b"\n")
print("Simulated live stream stopped on heartbeat timeout", len(lines) - 1, "samples")

m.mem_map(0x40003000, 0x1000)
seq = 0
fast = execute("lab3 fast5").split(b"\n", 1)[1]
assert len(fast) % 64 == 0 and fast[:2] == b"T6"
Path("build/fast.bin").write_bytes(fast)
registers.update(
    {
        0x669: bytes.fromhex("0c0403190f040004001400000000"),
        0x57B: b"\x10",
        0x66B: b"\x03",
        0x66C: b"\x19",
        0x632: b"\x0b",
        0x596: b"\x10\x0c",
        0x597: b"\x0c",
    }
)
assert execute("lab3 tune").startswith(b"T 0 10030b100c19 ")
for bad in ("000509120e1a", "060509120e01", "060501120e1a", "060509121f1a"):
    assert execute("lab3 tune " + bad).startswith(b"T -")
    assert all(addr == 0xEEEE for addr, val in writes)
assert execute("lab3 tune 060509120e1a").startswith(b"T 0 060509120e1a ")
print(
    "Simulated volatile settings, range rejection, readbacks and filter bit preservation passed"
)
m.mem_map(0x40000000, 0x1000)
m.hook_add(
    u.UC_HOOK_CODE,
    lambda uc, *_: uc.emu_stop(),
    begin=symbols["sys_reboot"],
    end=symbols["sys_reboot"],
)
for cmd, magic, reply in [("bootloader", 87, b"UF2 "), ("restart", 0, b"RESTART ")]:
    output.clear()
    m.mem_write(0x2003E000, b"lab3 " + cmd.encode() + b"\0")
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_R0, 0x2003E000)
    m.emu_start(symbols["command"] | 1, 0x20000, count=100000)
    assert (
        m.reg_read(UC_ARM_REG_PC) == symbols["sys_reboot"]
        and m.reg_read(UC_ARM_REG_R0) == 0
    )
    assert int.from_bytes(
        m.mem_read(0x4000051C, 4), "little"
    ) == magic and output.startswith(reply)
print(
    "Simulated UF2 and warm reset requests reached sys_reboot with GPREGRET 0x57 and 0x00"
)
