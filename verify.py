"""Offline checks only. Never open a device or write to a volume."""

import hashlib
import os
import re
import struct
import subprocess

from elftools.elf.elffile import ELFFile

from image_config import CDC, DAILY, IMAGE, LEFT, PRESSURE, RECOVERY, STUDIO, USB, Z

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
    enabled = """
        BT_SMP_APP_PAIRING_ACCEPT ZMK_BLE REBOOT BT_ASSERT BT_SETTINGS_USE_PRINTK
        BT_LL_SW_SPLIT BT_PERIPHERAL BT_SMP_SC_PAIR_ONLY BT_BONDABLE BT_SETTINGS
        SETTINGS_NVS BT_GATT_ENFORCE_SUBSCRIPTION BT_GATT_AUTO_SEC_REQ USE_DT_CODE_PARTITION
        HWINFO ZMK_SPLIT ZMK_SPLIT_BLE ZMK_KSCAN_GPIO_MATRIX
        ZMK_BOOTMODE_MAGIC_VALUE_BOOTLOADER_TYPE_ADAFRUIT_NRF52
    """
    disabled = """
        LOG CONSOLE SHELL ZMK_WPM ZMK_DISPLAY ZMK_RGB_UNDERGLOW ZMK_BACKLIGHT
        ZMK_BATTERY_REPORTING BT_EATT ZMK_BLE_CLEAR_BONDS_ON_START ZMK_SETTINGS_RESET_ON_START
        ZMK_POINTING USB_DEVICE_INITIALIZE_AT_BOOT USB_DFU_CLASS GPIO_AS_PINRESET
        NFCT_PINS_AS_GPIOS SOC_FLASH_NRF_UICR NRF_APPROTECT_LOCK BT_GATT_NOTIFY_MULTIPLE
        BT_PRIVACY PM_DEVICE_RUNTIME ZMK_SLEEP BT_KEYS_OVERWRITE_OLDEST
        ZMK_STUDIO_TRANSPORT_BLE DT_HAS_ZMK_BEHAVIOR_BLUETOOTH_ENABLED DT_HAS_ZMK_BEHAVIOR_RESET_ENABLED
    """
    if LEFT:
        enabled += " SHIELD_CORNE_LEFT TPS43_LEFT"
        disabled += " PM_DEVICE ZMK_STUDIO ZMK_SPLIT_ROLE_CENTRAL BT_CENTRAL ZMK_USB USB_DEVICE_HID TPS43 NRFX_TWIM0 BT_GAP_AUTO_UPDATE_CONN_PARAMS"
    else:
        enabled += """
            ZMK_KEYMAP_SETTINGS_STORAGE ZMK_KEYMAP_LAYER_REORDERING
            ZMK_BEHAVIOR_STUDIO_UNLOCK ZMK_BEHAVIOR_LOCAL_ID_TYPE_SETTINGS_TABLE BT_BAS
            SHIELD_CORNE_RIGHT TPS43 ZMK_USB USB_DEVICE_HID NRFX_TWIM0 BT_GAP_AUTO_UPDATE_CONN_PARAMS
            BT_GAP_PERIPHERAL_PREF_PARAMS ZMK_SPLIT_ROLE_CENTRAL BT_CENTRAL BT_GATT_CLIENT
        """
        disabled += " TPS43_LEFT"
    if DAILY:
        disabled += " BOOT_BANNER EARLY_CONSOLE EXCEPTION_DEBUG BT_ASSERT_VERBOSE"
        check(cfg["FAULT_DUMP"] == "0", "verbose fault dump")
    for needed, names in [
        (DAILY, "TPS43_DAILY"),
        (PRESSURE, "TPS43_PRESSURE_PROBE"),
        (RECOVERY, "TPS43_RECOVERY UART_LINE_CTRL"),
        (USB, "USB_DEVICE_STACK USB_NRFX"),
        (bool(CDC), "USB_CDC_ACM USB_COMPOSITE_DEVICE SERIAL UART_INTERRUPT_DRIVEN"),
        (
            STUDIO,
            "PM_DEVICE ZMK_STUDIO ZMK_STUDIO_LOCKING ZMK_STUDIO_LOCK_ON_DISCONNECT "
            "ZMK_STUDIO_RPC ZMK_STUDIO_TRANSPORT_UART ZMK_BEHAVIOR_METADATA",
        ),
    ]:
        for key in names.split():
            check((cfg.get(key) == "y") == needed, key)
    for key in enabled.split():
        check(cfg.get(key) == "y", key)
    for key in disabled.split():
        check(key not in cfg, key)
    expected = {
        "SETTINGS_NVS_SECTOR_COUNT": 4,
        "SETTINGS_NVS_SECTOR_SIZE_MULT": 1,
        "COMMON_LIBC_MALLOC_ARENA_SIZE": 16384,
        "ZMK_BOOTMODE_BOOTLOADER_MAGIC_VALUE": 0x57,
        "SYS_CLOCK_TICKS_PER_SEC": 32768,
        "ZMK_KSCAN_EVENT_QUEUE_SIZE": 64,
        "BT_MAX_PAIRED": 1 if LEFT else 2,
        "BT_MAX_CONN": 1 if LEFT else 2,
    }
    if LEFT:
        expected.update(ZMK_SPLIT_BLE_PERIPHERAL_POSITION_QUEUE_SIZE=64)
    else:
        expected.update(
            USB_MAX_NUM_TRANSFERS=8,
            TPS43_APPLE_WIDTH_MM=43,
            TPS43_APPLE_HEIGHT_MM=40,
            BT_PERIPHERAL_PREF_MIN_INT=9,
            BT_PERIPHERAL_PREF_MAX_INT=12,
            BT_PERIPHERAL_PREF_LATENCY=0,
            BT_PERIPHERAL_PREF_TIMEOUT=400,
            BT_CONN_PARAM_UPDATE_TIMEOUT=5000,
            BT_BUF_ACL_RX_SIZE=251,
            BT_ATT_TX_COUNT=12,
            BT_BUF_ACL_TX_COUNT=12,
            TPS43_MIN_BUDGET_US=15000,
            TPS43_MAX_BUDGET_US=30000,
            TPS43_CONTACT_TIMEOUT_MS=50,
            BT_DEVICE_APPEARANCE=969,
            BT_DIS_PNP_VID_SRC=1,
            BT_DIS_PNP_VID=76,
            BT_DIS_PNP_PID=0x265,
            BT_DIS_PNP_VER=0x110,
            BT_L2CAP_TX_MTU=247,
            ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS=1,
            ZMK_SPLIT_BLE_CENTRAL_POSITION_QUEUE_SIZE=96,
            ZMK_BLE_KEYBOARD_REPORT_QUEUE_SIZE=64,
            ZMK_BLE_CONSUMER_REPORT_QUEUE_SIZE=16,
            BT_BUF_ACL_TX_SIZE=251,
            TPS43_MAX_IN_FLIGHT=6,
        )
    for k, n in expected.items():
        check(int(cfg[k], 0) == n, k)
    cache = (Z.parent / "CMakeCache.txt").read_text()
    check(
        "examples/corne/macos.keymap" in cache
        and ("corne_left" if LEFT else "corne_right") in cache,
        "Corne Studio keymap",
    )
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
            "storage": (0x80000, 0x4000),
            "boot": (0xF4000, 0xC000),
        },
        "partition map",
    )
    if LEFT:
        check(
            "trackpad@74" not in dts
            and re.search('i2c0:[^}]*status = "disabled"', dts),
            "left bus",
        )
    else:
        check(
            re.search(
                r"i2c0_default:[^}]*0xc000011[^}]*0xb000014[^}]*bias-pull-up", dts
            )
            and re.search(
                r"i2c0:[^}]*clock-frequency = < 0x186a0 >;[^}]*zephyr,deferred-init",
                dts,
            ),
            "TWIM configuration",
        )
        check(
            re.search(
                r'pad: trackpad@74\s*\{\s*compatible = "azoteq,iqs572-tps43";\s*reg = < 0x74 >;',
                dts,
            ),
            "right sensor address",
        )
    image = (Z / "zmk.uf2").read_bytes()
    data = blocks(image)
    binary = (Z / "zmk.bin").read_bytes()
    vectors(binary)
    # Confirm the linked fixed-partition table, including its actual NVS entry.
    offset = binary.index(struct.pack("<III", 2, 0x80000, 0x4000))
    dev = struct.unpack_from("<I", binary, offset + 12)[0]
    table = b"".join(
        struct.pack("<IIII", index, *parts[name], dev)
        for index, name in [(0, "sd"), (1, "code"), (3, "boot"), (2, "storage")]
    )
    check(binary.count(table) == 1, "linked flash areas")
    check(struct.pack("<II", 0xEC000, 0x8000) not in binary, "original storage mapped")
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
        classes = check_usb(elf, cfg, dts)
        check("zephyr,settings-partition" not in dts, "settings override")
        check_matrix(dts)
        check_elf(elf, data)
    print(
        f"{IMAGE} application {START:#x}..{START + len(data) - 1:#x}, NVS 0x80000..0x83fff, USB classes {classes}"
    )
    print(hashlib.sha256(image).hexdigest())
    return image


def check_usb(elf, cfg, dts):
    section = elf.get_section_by_name("usb_descriptor")
    check(bool(section) == USB, "USB descriptor section")
    check(dts.count('compatible = "zephyr,cdc-acm-uart"') == len(CDC), "CDC nodes")
    check(("zmk,studio-rpc-uart = &studio;" in dts) == STUDIO, "Studio UART")
    if not USB:
        return []
    usb = section.data()
    check(
        struct.unpack_from("<HH", usb, 8) == ((0x1209, 7) if LEFT else (0x05AC, 0x0265))
        and (b"Corne 6B Left" if LEFT else b"Corne TPS43 E5") in usb,
        "USB ID",
    )
    classes = []
    while usb[0]:
        if usb[1] == 4:
            classes.append(usb[5])
        usb = usb[usb[0] :]
    if not LEFT:
        check(int(cfg["USB_REQUEST_BUFFER_SIZE"]) >= 72, "USB feature buffer")
    expected = [] if LEFT else [3, 3]
    if RECOVERY:
        expected += [2, 10]
    if not LEFT:
        expected += [3]
    if STUDIO:
        expected += [2, 10]
    check(classes == expected, "role USB classes")
    headers = (Z / "include/generated/zephyr/devicetree_generated.h").read_text()
    for i, label in enumerate(CDC):
        node = re.search(rf"#define DT_N_INST_{i}_zephyr_cdc_acm_uart (\w+)", headers)
        check(
            node
            and re.search(rf"#define DT_N_NODELABEL_{label}\s+{node[1]}\b", headers),
            label,
        )
    return classes


def check_matrix(dts):
    check(
        "zmk,kscan = &kscan0;" in dts
        and "zmk,physical-layout = &foostan_corne_6col_layout;" in dts,
        "scanner",
    )
    node = dts.split("kscan0: kscan {")[1].split("}")[0]
    check(
        'status = "disabled"' not in node and 'diode-direction = "col2row"' in node,
        "matrix direction",
    )
    for name, pins, flags in [
        ("row", [4, 5, 6, 7], 32),
        ("col", [21, 20, 19, 18, 15, 14] if LEFT else [14, 15, 18, 19, 20, 21], 0),
    ]:
        value = node.split(name + "-gpios = ")[1].split(";")[0]
        check(
            value == ", ".join(f"< &pro_micro {pin:#x} {flags:#x} >" for pin in pins),
            name,
        )


def check_elf(elf, payload):
    regions = []
    for seg in elf.iter_segments():
        if seg["p_type"] != "PT_LOAD":
            continue
        p, v, n = (seg[k] for k in ("p_paddr", "p_vaddr", "p_filesz"))
        if n:
            check(START <= p and p + n <= LIMIT, "ELF flash bounds")
            # objcopy fills inter-section alignment holes with erased flash (0xff).
            expected = bytearray([0xFF]) * n
            for sec in elf.iter_sections():
                if (
                    seg.section_in_segment(sec)
                    and sec["sh_type"] != "SHT_NOBITS"
                    and sec["sh_size"]
                ):
                    i = sec["sh_addr"] - v
                    expected[i : i + sec["sh_size"]] = sec.data()
            check(
                payload[p - START : p - START + n] == expected, "ELF differs from UF2"
            )
            regions.append((v, seg.data()))
        if v >= 0x20000000:
            check(0x20000000 <= v and v + seg["p_memsz"] <= 0x20040000, "RAM bounds")

    def read(addr, size):
        for base, data in regions:
            if base <= addr and addr + size <= base + len(data):
                return data[addr - base : addr - base + size]
        raise ValueError(f"bad address {addr:x}")

    syms = {
        s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()
    }
    for expected, names in [
        (USB, "__init_zmk_usb_init usb_enable __usb_descriptor_start"),
        (RECOVERY, "tps43_command _k_thread_data_tps43_recovery recovery_thread"),
        (bool(CDC), "cdc_acm_cfg_0 cdc_acm_fifo_fill"),
        (len(CDC) == 2, "cdc_acm_cfg_1"),
        (
            not DAILY,
            "bt_conn_cb_split_link split_disconnected split_security_changed split_permit "
            "key_drops key_failures split_security activity_timer",
        ),
        (
            not LEFT and not DAILY,
            "output_arm open_work close_work select_work usb_work",
        ),
        (PRESSURE, "pressure_read samples"),
        (
            STUDIO,
            "__init_uart_rpc_interface_init _k_thread_data_studio_rpc_thread "
            "zmk_studio_core_unlock set_layer_binding zmk_keymap_save_changes",
        ),
    ]:
        for name in names.split():
            check((name in syms) == expected, name)
    if DAILY:
        for name in (
            "assert_print",
            "uart_transport_read_thread",
            "split_start",
            "tps43_split_start",
            "local_identity",
            "observe",
            "pressure_read",
        ):
            check(name not in syms, name)
        for cmd in (
            b"pressure",
            b"pair",
            b"keys",
            b"status",
            b"arm",
            b"disarm",
            b"permit ",
            b"identity",
            b"usb",
            b"ble",
        ):
            check(b"e5 " + cmd not in payload, f"unexpected control {cmd}")
    services = ["_1_gatt_svc", "_2_gap_svc"]
    if LEFT:
        services += ["dis_svc", "split_svc"]
    else:
        services += [
            "apple01_management",
            "apple02_touch",
            "apple03_actuator",
            "bas",
            "dis_svc",
            "hog_svc",
        ]
    start = syms["_bt_gatt_service_static_list_start"]
    end = syms["_bt_gatt_service_static_list_end"]
    check(
        [syms[name] for name in services] == list(range(start, end, 8)),
        "BLE service inventory",
    )
    for name in (
        "kscan_matrix_read",
        "tps43_split_permitted",
        "zmk_physical_layout_kscan_callback",
    ):
        check(name in syms, name)
    for name in (
        "link_history",
        "delivery_snapshot",
        "local_edges",
        "split_edges",
        "role_history",
    ):
        check(name not in syms, name)
    tool = (
        os.environ["ZEPHYR_SDK_INSTALL_DIR"]
        + "/arm-zephyr-eabi/bin/arm-zephyr-eabi-objdump"
    )
    dis = subprocess.check_output([tool, "-d", Z / "zmk.elf"], text=True)
    if DAILY:
        # Zephyr's sys_reboot retains one unreachable printk if the CPU fails to reset.
        for proc in dis.split("\n\n"):
            if re.search(r"\bbl?\w*\s+[0-9a-f]+ <printk>", proc):
                check(RECOVERY and "<sys_reboot>:" in proc, "unexpected printk caller")
        if not RECOVERY:
            check("printk" not in syms and "vprintk" not in syms, "debug output")
    if USB:
        check(
            dis.count("<usb_enable>") == 2
            and "<usb_enable>" in dis.split("<zmk_usb_init>:")[1].split("\n\n")[0],
            "USB enable count",
        )
    if RECOVERY:
        # In this pinned Cortex-M build init_entry follows thread, stack and size.
        entry = struct.unpack(
            "<I", read(syms["_k_thread_data_tps43_recovery"] + 12, 4)
        )[0]
        check(
            entry == syms["recovery_thread"]
            and "<tps43_command>"
            in dis.split("<recovery_thread>:")[1].split("\n\n")[0],
            "dedicated CDC thread dispatch",
        )
    check(
        struct.unpack("<I", read(syms["layouts"] + 4, 4))[0]
        == syms["_zmk_physical_layout_DT_N_S_foostan_corne_6col_layout"],
        "six-column split layout index",
    )
    if LEFT:
        for name in (
            "split_svc",
            "left_identity",
            "accept_split",
            "zmk_peripheral_ble_init",
            "send_position_state_callback",
        ):
            check(name in syms, name)
        for name in (
            "zmk_usb_hid_init",
            "hog_svc",
            "apple02_touch",
            "sensor_run",
            "zmk_ble_init",
        ):
            check(name not in syms, name)
        return
    check("split_central_notify_func" in syms and "split_svc" not in syms, "central")
    check("settings_handler_endpoints" not in syms, "per-session USB preference")
    for name in ("behavior_handle_commit", "keymap_handle_set", "keymap_handle_commit"):
        check(name in syms, name)
    cursor = syms["__usb_descriptor_start"] + 27
    check(syms["pad_if"] == cursor, "Apple interfaces first")
    cursor += 50
    if RECOVERY:
        check(syms["cdc_acm_cfg_0"] == cursor, "recovery first CDC")
        cursor += 66
    check(syms["hid_cfg_0"] == cursor, "keyboard order")
    if STUDIO:
        check(syms[f"cdc_acm_cfg_{int(RECOVERY)}"] == cursor + 25, "Studio last")
    for name in (
        "pad_request",
        "pad_descriptor",
        "pad_complete",
        "pad_status",
        "apple_usb_send",
    ):
        check(name in syms, name)
    services = ["apple01_management", "apple02_touch", "apple03_actuator"]
    refs = [
        [(144, 1)],
        [(2, 1)]
        + [(i, 3) for i in (0, 1, 2, 219, 209, 211, 208, 161, 217, 127, 200, 241)],
        [(34, 3), (35, 3), (83, 2)],
    ]
    services.append("hog_svc")
    refs.append([(49, 1), (50, 1)])
    for name in (
        "_k_thread_data_tps43_sensor",
        "tps43_identity",
        "zmk_usb_hid_init",
        "zmk_ble_init",
        "zmk_keymap_position_state_changed",
        "zmk_hog_send_keyboard_report",
        "zmk_hog_send_consumer_report",
        "zmk_usb_hid_send_keyboard_report",
        "zmk_usb_hid_send_consumer_report",
        "zmk_event_sub_tps43_endpointzmk_endpoint_changed",
        "sensor_run",
        "sensor_prepare",
        "sensor_read",
        "track",
        "cancel_contacts",
        "expire_contacts",
        "apple_frame",
        "apple_tail",
        "bt_gatt_notify_cb",
        "tps43_pairing_open",
    ):
        check(name in syms, name)
    check(
        read(syms["default_profile"], 13)
        == bytes([2, 1, 6, 8, 9, 13, 9, 15, 50, 150, 250, 60, 12]),
        "sensor profile",
    )
    for sym in elf.get_section_by_name(".symtab").iter_symbols():
        if sym.name == "zmk_hid_report_desc":
            desc = read(sym["st_value"], sym["st_size"])
            check(
                bytes([0x85, 49]) in desc
                and bytes([0x85, 50]) in desc
                and bytes([0x85, 2]) not in desc,
                "keyboard and consumer ID isolation",
            )
    check(sorted(services, key=syms.get) == services, "service order")
    for name, expected in zip(services, refs):
        attrs, count = struct.unpack("<II", read(syms[name], 8))
        found = []
        for i in range(count):
            uuid, rd, wr, user, perm = struct.unpack("<5I", read(attrs + 20 * i, 20))
            kind = int.from_bytes(read(uuid + 2, 2), "little")
            if i == 0:
                check(
                    kind == 0x2800 and read(user + 2, 2) == b"\x12\x18", "HID primary"
                )
            if kind in (0x2A4B, 0x2A4D, 0x2902, 0x2908) or (
                name != "hog_svc" and kind in (0x2A4A, 0x2A4C)
            ):
                check(perm >> 16 == (4 if rd else 0) | (8 if wr else 0), "encryption")
            if kind == 0x2908:
                found.append(tuple(read(user, 2)))
            if name != "hog_svc" and i == 8 and expected[0][1] == 1:
                check(
                    kind == 0x2A4D and tuple(read(user, 2)) == expected[0],
                    "input index",
                )
            if name != "hog_svc" and i == 4:
                addr, size = struct.unpack("<II", read(user, 8))
                check(
                    kind == 0x2A4B and size == [31, 213, 36][services.index(name)],
                    "map",
                )
                check(addr == syms[name.split("_")[1] + "_map"], "report map binding")
        check(found == expected, f"report references {name} {found}")
    return len(services)


if __name__ == "__main__":
    verify()
