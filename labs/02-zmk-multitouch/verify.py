"""Fail closed on unexpected UF2 writes, linked regions, board or BLE topology."""
import hashlib
from pathlib import Path
import re
import struct
import sys
from elftools.elf.elffile import ELFFile

START, LIMIT = 0x26000, 0x86000
ROOT = Path(__file__).resolve().parent


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unpack_uf2(image):
    count, rem = divmod(len(image), 512)
    require(count and not rem and START + count * 256 <= LIMIT, "size outside app")
    payload = bytearray()
    for i in range(count):
        block = image[i*512:(i+1)*512]
        header = (0x0A324655, 0x9E5D5157, 0x2000, START+256*i, 256, i, count, 0xADA52840)
        require(struct.unpack_from("<8I", block) == header, f"bad block {i}")
        require(struct.unpack_from("<I", block, 508)[0] == 0x0AB16F30, "bad trailer")
        payload.extend(block[32:288])
    sp, reset = struct.unpack_from("<II", payload)
    require(0x20000100 < sp <= 0x20040000 and sp % 8 == 0, "invalid stack")
    require(START < reset < START+len(payload) and reset & 1, "invalid reset")
    return payload


def check_config(folder, combo):
    conf = dict(re.findall(r'^CONFIG_(\w+)=(.*)$', (folder/'.config').read_text(), re.M))
    enabled = "ZMK_BLE BT_HCI_HOST BT_LL_SW_SPLIT BT_PERIPHERAL BT_SMP BT_SMP_SC_PAIR_ONLY BT_BONDABLE BT_SETTINGS SETTINGS_NVS BT_GATT_AUTO_SEC_REQ USB_CDC_ACM ZMK_HID_REPORT_TYPE_HKRO USE_DT_CODE_PARTITION"
    disabled = "ZMK_USB USB_DEVICE_HID ZMK_SPLIT ZMK_EXT_POWER ZMK_BLE_CLEAR_BONDS_ON_START GPIO_AS_PINRESET NFCT_PINS_AS_GPIOS SOC_FLASH_NRF_UICR BT_GATT_NOTIFY_MULTIPLE BT_PRIVACY"
    for key in enabled.split():
        require(conf.get(key) == "y", key)
    for key in disabled.split():
        require(key not in conf, key)
    expected = dict(BT_MAX_PAIRED=1, BT_MAX_CONN=1, BT_DEVICE_APPEARANCE=969,
                    BT_DIS_PNP_VID_SRC=1, BT_DIS_PNP_VID=76, BT_DIS_PNP_PID=0x265,
                    BT_DIS_PNP_VER=0x110, FLASH_LOAD_OFFSET=START, FLASH_LOAD_SIZE=LIMIT-START,
                    SETTINGS_NVS_SECTOR_COUNT=4, SETTINGS_NVS_SECTOR_SIZE_MULT=1,
                    ZMK_HID_KEYBOARD_REPORT_SIZE=6, BT_L2CAP_TX_MTU=247, COMMON_LIBC_MALLOC_ARENA_SIZE=16384)
    for key, value in expected.items():
        require(int(conf[key], 0) == value, key)
    require(conf["BOARD_TARGET"] == '"nice_nano@2.0.0/nrf52840/zmk"', "board")
    require(conf["BT_DEVICE_NAME"] == ('"ZMK Combo Lab"' if combo else '"ZMK Pad Lab"'), "name")
    dts = (folder/'zephyr.dts').read_text()
    partitions = {label: (int(start,16), int(size,16)) for label, start, size in
                  re.findall(r'(\w+)_partition: partition@\w+\s*\{\s*reg = < (0x\w+) (0x\w+) >;', dts)}
    expected = dict(sd=(0,START), code=(START,LIMIT-START), boot=(0xf4000,0xc000),
                    storage=(0x8a000 if combo else 0x86000,0x4000))
    require(partitions == expected and "zephyr,settings-partition" not in dts, str(partitions))
    require("zmk,kscan =" not in dts and "zmk,matrix-input =" not in dts, "physical inputs")
    return partitions["storage"][0]


def check_elf(elf, payload, combo):
    regions = []
    for seg in elf.iter_segments():
        if seg["p_type"] != "PT_LOAD":
            continue
        p, v, n = (seg[k] for k in ("p_paddr","p_vaddr","p_filesz"))
        if n:
            require(START <= p and p+n <= LIMIT, "ELF flash bounds")
            # objcopy fills inter-section alignment holes with erased flash (0xff).
            expected = bytearray([0xff]) * n
            for sec in elf.iter_sections():
                if seg.section_in_segment(sec) and sec["sh_type"] != "SHT_NOBITS" and sec["sh_size"]:
                    i = sec["sh_addr"]-v
                    expected[i:i+sec["sh_size"]] = sec.data()
            require(payload[p-START:p-START+n] == expected, "ELF differs from UF2")
            regions.append((v, seg.data()))
        if v >= 0x20000000:
            require(0x20000100 <= v and v+seg["p_memsz"] <= 0x20040000, "RAM bounds")

    def read(addr, size):
        for base, data in regions:
            if base <= addr and addr+size <= base+len(data):
                return data[addr-base:addr-base+size]
        raise ValueError(f"bad address {addr:x}")

    syms = {s.name:s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    services = ["lab01_management", "lab02_touch", "lab03_actuator"]
    refs = [[(144,1)], [(2,1)]+[(i,3) for i in (0,1,2,219,209,211,208,161,217,127,200,241)],
            [(34,3),(35,3),(83,2)]]
    if combo:
        services.append("lab04_keyboard")
        refs.append([(49,1)])
        for name in ("raise_zmk_position_state_changed","zmk_keymap_position_state_changed",
                     "hid_listener","zmk_hid_press","zmk_endpoint_send_report","zmk_hog_send_keyboard_report"):
            require(name in syms, name)
    require(("lab04_keyboard" in syms) == combo, "keyboard presence")
    require(sorted(services,key=syms.get)==services, "service order")
    for name, expected in zip(services,refs):
        attrs, count = struct.unpack("<II",read(syms[name],8))
        found = []
        for i in range(count):
            uuid, rd, wr, user, perm = struct.unpack("<5I", read(attrs+20*i,20))
            kind = int.from_bytes(read(uuid+2,2),"little")
            if i == 0:
                require(kind == 0x2800 and read(user+2,2)==b'\x12\x18', "HID primary")
            if kind in (0x2a4a,0x2a4b,0x2a4c,0x2a4d,0x2902,0x2908):
                require(perm>>16 == (4 if rd else 0) | (8 if wr else 0), "encryption")
            if kind == 0x2908:
                found.append(tuple(read(user,2)))
            if i == 8 and expected[0][1]==1:
                require(kind == 0x2a4d and tuple(read(user,2))==expected[0], "input index")
            if i == 4:
                addr, size = struct.unpack("<II",read(user,8))
                require(kind==0x2a4b and size==[31,213,36,43][services.index(name)], "map")
                require(addr==syms[name.split('_')[1]+'_map'], "report map binding")
        require(found==expected, f"report references {name}")
    return len(services)


def verify(stage):
    require(stage in ("pad","combo"), "stage")
    folder=ROOT/'build'/stage/'zephyr'
    image=(folder/'zmk.uf2').read_bytes()
    payload=unpack_uf2(image)
    binary=(folder/'zmk.bin').read_bytes()
    require(payload==binary.ljust(len(payload),b'\0') and len(payload)-len(binary)<256,"binary mismatch")
    storage=check_config(folder, stage=="combo")
    with (folder/'zmk.elf').open("rb") as f:
        services=check_elf(ELFFile(f),payload,stage=="combo")
    print(f"{stage}: {len(image)//512} blocks {START:#07x}..{START+len(payload)-1:#07x}, "
          f"NVS {storage:#07x}..{storage+0x3fff:#07x}, {services} HID services, native Zephyr LL, CDC only")
    print(hashlib.sha256(image).hexdigest())


if __name__=="__main__":
    for stage in sys.argv[1:] or ("pad","combo"):
        verify(stage)
