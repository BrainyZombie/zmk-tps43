"""Offline checks only. Never open a device or write to a volume."""

import hashlib
import re
import struct
from pathlib import Path

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
Z = ROOT / "build/right/zephyr"
START, LIMIT, FAMILY = 0x26000, 0x6E000, 0xADA52840


def check(ok, what):
    if not ok:
        raise ValueError(what)


def blocks(image, base=START, limit=LIMIT, family=FAMILY):
    n, rem = divmod(len(image), 512)
    check(n and not rem and base + n * 256 <= limit, "UF2 length or bounds")
    data = bytearray()
    for i in range(n):
        b = image[i * 512 : i * 512 + 512]
        expected = (0x0A324655, 0x9E5D5157, 0x2000, base + 256 * i, 256, i, n, family)
        check(struct.unpack_from("<8I", b) == expected, f"UF2 header {i}")
        check(struct.unpack_from("<I", b, 508)[0] == 0x0AB16F30, f"UF2 trailer {i}")
        data.extend(b[32:288])
    return data


def vectors(data):
    sp, entry = struct.unpack_from("<II", data)
    check(
        0x20000000 < sp <= 0x20040000
        and sp % 8 == 0
        and entry & 1
        and START < entry < START + len(data),
        "application vectors",
    )


def verify():
    cfg = dict(
        re.findall(r"^CONFIG_(\w+)=(.*)$", (Z / ".config").read_text(), re.MULTILINE)
    )
    for k in [
        "BT_BONDABLE",
        "BT_SETTINGS",
        "BT_CENTRAL",
        "ZMK_BLE",
        "ZMK_USB",
        "ZMK_SPLIT",
        "ZMK_KSCAN",
        "ZMK_BOOTMODE_TO_MAGIC_VALUE_MAPPER",
        "MPU_ALLOW_FLASH_WRITE",
        "FLASH",
        "SETTINGS",
        "NVS",
        "INPUT",
        "CONSOLE",
        "LOG",
        "USB_DEVICE_HID",
        "USB_DFU_CLASS",
        "GPIO_AS_PINRESET",
        "NFCT_PINS_AS_GPIOS",
        "SOC_FLASH_NRF_UICR",
        "NRFX_NVMC",
        "NRF_APPROTECT_LOCK",
    ]:
        check(k not in cfg, k)
    for k in [
        "BT",
        "BT_LL_SW_SPLIT",
        "BT_PERIPHERAL",
        "BT_SMP_SC_PAIR_ONLY",
        "REBOOT",
        "USB_CDC_ACM",
        "USB_DEVICE_INITIALIZE_AT_BOOT",
        "USE_DT_CODE_PARTITION",
        "NRFX_TWIM0",
    ]:
        check(cfg.get(k) == "y", k)
    check(cfg["BOARD_TARGET"] == '"nice_nano@2.0.0/nrf52840/zmk"', "board")
    check(
        int(cfg["FLASH_LOAD_OFFSET"], 0) == START
        and int(cfg["FLASH_LOAD_SIZE"], 0) == LIMIT - START,
        "linker bounds",
    )
    dts = (Z / "zephyr.dts").read_text()
    parts = {
        k: (int(a, 16), int(b, 16))
        for k, a, b in re.findall(
            r"(\w+)_partition: partition@\w+\s*\{\s*reg = < (0x\w+) (0x\w+) >;", dts
        )
    }
    check(
        parts
        == {
            "sd": (0, START),
            "code": (START, LIMIT - START),
            "storage": (0xEC000, 0x8000),
            "boot": (0xF4000, 0xC000),
        },
        "partition map",
    )
    check(
        re.search(r"i2c0_default:[^}]*0xc000011[^}]*0xb000014[^}]*bias-pull-up", dts)
        and re.search(
            r"i2c0:[^}]*clock-frequency = < 0x186a0 >;[^}]*zephyr,deferred-init", dts
        ),
        "TWIM configuration",
    )
    check(
        re.search(
            r'pad: trackpad@74\s*\{\s*compatible = "azoteq,iqs572-lab";\s*reg = < 0x74 >;',
            dts,
        ),
        "right sensor address",
    )
    image = (Z / "zmk.uf2").read_bytes()
    data = blocks(image)
    binary = (Z / "zmk.bin").read_bytes()
    vectors(binary)
    check(data == binary + bytes(-len(binary) % 256), "UF2 differs from binary")
    with (Z / "zmk.elf").open("rb") as stream:
        elf = ELFFile(stream)
        for seg in elf.iter_segments():
            if seg["p_type"] != "PT_LOAD":
                continue
            p, v, n, m = (seg[k] for k in ("p_paddr", "p_vaddr", "p_filesz", "p_memsz"))
            check(
                START <= v <= v + m <= LIMIT or 0x20000000 <= v <= v + m <= 0x20040000,
                "ELF memory range",
            )
            if not n:
                continue
            check(START <= p < p + n <= START + len(binary), "ELF flash range")
            for section in elf.iter_sections():
                if (
                    seg.section_in_segment(section)
                    and section["sh_type"] != "SHT_NOBITS"
                ):
                    off = p - START + section["sh_addr"] - v
                    check(
                        data[off : off + section["sh_size"]] == section.data(),
                        section.name,
                    )
        usb = elf.get_section_by_name("usb_descriptor").data()
        check(
            struct.unpack_from("<HH", usb, 8) == (0x1209, 5)
            and b"TPS43 BLE Lab" in usb,
            "USB ID",
        )
        classes = []
        while usb[0]:
            if usb[1] == 4:
                classes.append(usb[5])
            usb = usb[usb[0] :]
        check(classes == [2, 10], "expected CDC control and data only")
        names = {s.name for s in elf.get_section_by_name(".symtab").iter_symbols()}
        check(
            {
                "track",
                "default_profile",
                "valid_profile",
                "sensor_run",
                "cancel_contacts",
                "expire_contacts",
                "sensor_prepare",
                "sensor_read",
                "acquire",
                "encode_sample",
                "inspect",
                "main",
                "sys_reboot",
                "command",
                "zmk_event_manager_raise",
                "zmk_event_sub_transportlab_sample",
                "bt_gatt_notify_cb",
                "bt_enable",
            }
            <= names,
            "missing capture code",
        )
        symbols = {
            s.name: s["st_value"]
            for s in elf.get_section_by_name(".symtab").iter_symbols()
        }
        check(
            cfg["BT_DEVICE_APPEARANCE"] == "0" and cfg["BT_MAX_CONN"] == "1",
            "BLE identity",
        )
        check(
            not any(
                n.startswith(("zmk_hid", "zmk_keymap", "zmk_hog", "zmk_endpoints"))
                for n in names
            ),
            "input code",
        )
        base = symbols["_bt_gatt_service_static_list_start"]
        check(
            symbols["_bt_gatt_service_static_list_end"] == base + 24
            and [symbols[n] for n in ("_1_gatt_svc", "_2_gap_svc", "lab_svc")]
            == [base, base + 8, base + 16],
            "service list",
        )
        addr, n = struct.unpack_from("<II", binary, base + 16 - START)
        check(n == 4 and addr == symbols["attr_lab_svc"], "custom attributes")
        attrs = [
            struct.unpack_from("<IIIIHH", binary, addr - START + i * 20)
            for i in range(4)
        ]
        check(
            [a[-1] for a in attrs] == [1, 1, 8, 12]
            and attrs[2][2] == symbols["unlock"],
            "encrypted write + CCC",
        )
        from uuid import UUID

        for ptr, num in zip([attrs[0][3], attrs[2][0]], ("00", "01")):
            uuid = UUID("43ec04" + num + "-44aa-49b8-ace1-4447ec325bb1")
            check(
                binary[ptr - START + 1 : ptr - START + 17] == uuid.bytes[::-1],
                "lab UUID",
            )
    print(
        f"{len(data) // 256} blocks 0x{START:x}..0x{START + len(data) - 1:x}, "
        f"page end 0x{(START + len(data) + 4095) // 4096 * 4096 - 1:x}, CDC only, custom GATT, flash/settings off"
    )
    print(hashlib.sha256(image).hexdigest(), " build/right/zephyr/zmk.uf2")
    return image


if __name__ == "__main__":
    verify()
