"""Exercise the linked Cortex-M application. All time, I2C and USB are simulated."""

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
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
    UC_CPU_ARM_CORTEX_M4,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from image_config import DAILY, LEFT, RECOVERY, VERSION, Z

m = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB | u.UC_MODE_MCLASS)
m.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
m.mem_map(0, 0x100000)
m.mem_map(0x20000000, 0x40000)
with (Z / "zmk.elf").open("rb") as stream:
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
short_write = False


def fifo(dev, buf, n):
    output.extend(m.mem_read(buf, n))
    return n - int(short_write)


if RECOVERY:
    hook("cdc_acm_fifo_fill", fifo)
hook(
    "z_impl_k_sleep",
    lambda ms, *_: delays.append((ms, bytes(output))),
)
m.mem_map(0x40000000, 0x1000)
if RECOVERY:
    m.hook_add(
        u.UC_HOOK_CODE,
        lambda uc, *_: uc.emu_stop(),
        begin=symbols["sys_reboot"],
        end=symbols["sys_reboot"],
    )


def execute(cmd, reply, magic=None):
    output.clear()
    delays.clear()
    m.mem_write(0x2003E000, b"e5 " + cmd.encode() + b"\0")
    m.mem_write(0x4000051C, b"\xaa" * 8)
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_R0, 0x2003E000)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols["tps43_command"] | 1, 0x20000, count=100000)
    expected = reply + b" %08x\n" % zlib.crc32(reply)
    assert output == expected, output
    if magic is not None:
        assert delays == [(32768 // 4, expected)], delays
        assert (
            m.reg_read(UC_ARM_REG_PC) == symbols["sys_reboot"]
            and m.reg_read(UC_ARM_REG_R0) == 0
        )
        assert m.mem_read(0x4000051C, 8) == struct.pack("<I", magic) + b"\xaa" * 4

    else:
        assert m.reg_read(UC_ARM_REG_PC) == 0x20000 and not delays
        assert m.mem_read(0x4000051C, 8) == b"\xaa" * 8


if not __debug__:
    raise RuntimeError("Run linked tests without Python optimization")


def check_bond_key():
    # Test the settings key format with synthetic data, never actual NVS.
    scratch = 0x20038000
    m.mem_write(scratch, bytes([0xCC]) * 64)
    m.mem_write(scratch + 64, b"keys\0")
    m.mem_write(scratch + 80, bytes.fromhex("01 ef cd ab 03 02 c1"))
    m.mem_write(0x2003FFE0, bytes(4))
    m.reg_write(UC_ARM_REG_SP, 0x2003FFE0)
    m.reg_write(UC_ARM_REG_R0, scratch)
    m.reg_write(UC_ARM_REG_R1, 64)
    m.reg_write(UC_ARM_REG_R2, scratch + 64)
    m.reg_write(UC_ARM_REG_R3, scratch + 80)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols["bt_settings_encode_key"] | 1, 0x20000, count=100000)
    assert m.reg_read(UC_ARM_REG_PC) == 0x20000
    assert bytes(m.mem_read(scratch, 64)).startswith(b"bt/keys/c10203abcdef1\0")


if __name__ == "__main__":
    check_bond_key()
    if DAILY:
        for name in ["tps43_split_permitted"] + (
            [] if LEFT else ["tps43_pairing_open"]
        ):
            m.reg_write(UC_ARM_REG_SP, 0x20040000)
            m.reg_write(UC_ARM_REG_R0, 0x20038000)
            m.reg_write(UC_ARM_REG_LR, 0x20001)
            m.emu_start(symbols[name] | 1, 0x20000, count=100)
            assert (
                m.reg_read(UC_ARM_REG_PC) == 0x20000 and m.reg_read(UC_ARM_REG_R0) == 0
            )
    if RECOVERY:
        execute("version", VERSION.encode())
        for invalid in (
            "bootloader extra",
            "restart extra",
            "metrics",
            "link 0",
            "half 0",
        ):
            execute(invalid, b"ERR command")
    if DAILY and RECOVERY:
        for cmd in (
            "identity",
            "permit 0102030405c0",
            "keys",
            "arm",
            "arm-usb",
            "disarm",
            "pair",
            "usb",
            "ble",
            "status",
            "pressure-start",
            "pressure",
        ):
            execute(cmd, b"ERR command")
    if not DAILY:
        if LEFT:
            execute("arm", b"ERR command")
        else:
            execute("arm", b"NOT READY")
        hook("z_impl_k_uptime_ticks", lambda *_: m.reg_write(UC_ARM_REG_R1, 0))
        keys = b"split_sec=0 drops=0 failed=0 up=0"
        execute("keys", keys)
        if LEFT:
            execute("status", keys)
        else:
            execute(
                "status",
                b"armed=0 sync=0 paired=0 pairing=0 sec=0 mtu=0 interval=0 sub=0 ble=0 "
                b"usb=0 feature=0 usb_tx=0 ble_tx=0 valid=0 age=0 contacts=0 faults=0 dropped=0 err=0 up=0",
            )
    for row in range(4):
        for col in range(6):
            m.reg_write(UC_ARM_REG_SP, 0x20040000)
            m.reg_write(
                UC_ARM_REG_R0,
                symbols["zmk_matrix_transform_DT_N_S_keymap_transform_0"],
            )
            m.reg_write(UC_ARM_REG_R1, row)
            m.reg_write(UC_ARM_REG_R2, col)
            m.reg_write(UC_ARM_REG_LR, 0x20001)
            m.emu_start(
                symbols["zmk_matrix_transform_row_column_to_position"] | 1,
                0x20000,
                count=500,
            )
            pos = m.reg_read(UC_ARM_REG_R0)
            global_col = col + (0 if LEFT else 6)
            expected = (
                row * 12 + global_col
                if row < 3
                else (33 + global_col if 3 <= global_col <= 8 else 0xFFFFFFEA)
            )
            assert m.reg_read(UC_ARM_REG_PC) == 0x20000 and pos == expected, (
                row,
                col,
                pos,
                expected,
            )
    print(VERSION, "linked transform passed 21 keys and three unused locations")
    if not RECOVERY:
        assert DAILY and "tps43_command" not in symbols
        sys.exit(0)
    for armed in [None] if LEFT else [0, 1]:
        if not LEFT:
            m.mem_write(symbols["stats"], struct.pack("<I", armed))
        for cmd, magic, reply in [
            ("bootloader", 87, b"UF2"),
            ("restart", 0, b"RESTART"),
        ]:
            # Without a complete ACK the handler must return without resetting.
            short_write = True
            execute(cmd, reply)
            short_write = False
            execute(cmd, reply, magic)
            print(
                f"Linked ARM simulated armed={armed} {cmd} -> {reply.decode()} + CRC, 250 ms, GPREGRET[0]={magic:#04x}, sys_reboot(WARM)"
            )
