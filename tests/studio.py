"""Run framed Studio requests in the actual ARM image. No host input or flash."""

import struct
import subprocess
import sys
from pathlib import Path

from arm import UC_ARM_REG_PC, UC_ARM_REG_SP, delays, execute
from chords import call, hook, m, reports, symbols, test_chords
from image_config import BUILD, RECOVERY, STUDIO

if STUDIO:
    root = Path(__file__).resolve().parents[1]
    proto = root / ".work/zmk/modules/msgs/zmk-studio-messages/proto/zmk"
    out = BUILD / "studio"
    out.mkdir(exist_ok=True)
    subprocess.run(
        [
            "protoc",
            f"--python_out={out}",
            *sorted(p.name for p in proto.glob("*.proto")),
        ],
        cwd=proto,
        check=True,
    )
    sys.path.insert(0, str(out))
    from studio_pb2 import Request, Response

test_chords()
writes = {}
frames = bytearray()
connected = True
stalled = False


def save(name, data, length):
    key = bytes(m.mem_read(name, 48)).split(b"\0")[0].decode()
    writes[key] = bytes(m.mem_read(data, length))


def drain(buf, *_):
    if stalled:
        return
    # Simulate an immediately draining UART at the ring buffer boundary.
    addr, _, end, _, start, _, _, size = struct.unpack("<8I", m.mem_read(buf, 32))
    frames.extend(m.mem_read(addr + i % size, 1)[0] for i in range(start, end))
    m.mem_write(buf + 16, bytes(m.mem_read(buf + 4, 12)))


def rpc(**kwargs):
    raw = Request(request_id=123, keymap=kwargs).SerializeToString()
    packet = bytearray([0xAB])
    for b in raw:
        if b in (0xAB, 0xAC, 0xAD):
            packet.append(0xAC)
        packet.append(b)
    packet.append(0xAD)
    m.mem_write(0x20039000, bytes(packet))
    assert call("ring_buf_put", symbols["rpc_rx_buf"], 0x20039000, len(packet)) == len(
        packet
    )
    frames.clear()
    m.reg_write(UC_ARM_REG_SP, 0x2003FFE0)
    m.emu_start(symbols["rpc_main"] | 1, symbols["z_impl_k_sem_take"], count=3000000)
    assert m.reg_read(UC_ARM_REG_PC) == symbols["z_impl_k_sem_take"]
    if stalled:
        assert not frames
        return None
    stream = iter(frames)
    for b in stream:
        assert b == 0xAB
        payload = bytearray()
        for b in stream:
            if b == 0xAD:
                break
            payload.append(next(stream) if b == 0xAC else b)
        response = Response.FromString(bytes(payload))
        if response.HasField("request_response"):
            assert response.request_response.request_id == 123
            return response.request_response
    raise AssertionError(frames)


def route():
    return m.mem_read(symbols["current_instance"], 1)[0]


def cable(status, expected):
    call("usb_status_cb", status)
    call("update_current_endpoint")
    assert route() == expected, (status, route())


def lower(pos):
    for p, down in ((37, 1), (pos, 1), (pos, 0), (37, 0)):
        result = call("zmk_keymap_position_state_changed", 0, p, down)
        # ZMK output selection has no release callback (-ENOTSUP).
        assert result == (0xFFFFFF7A if p in (13, 14) and not down else 0), (
            p,
            down,
            result,
        )


for name in (
    "z_impl_k_mutex_lock",
    "z_impl_k_mutex_unlock",
    "k_work_reschedule",
):
    hook(name, lambda *_: 0)
hook("settings_save_one", save)
if STUDIO:
    hook("cdc_acm_irq_rx_enable", lambda *_: 0)
    hook("cdc_acm_irq_rx_disable", lambda *_: 0)
    hook("tx_notify", drain)
hook("zmk_ble_active_profile_is_connected", lambda *_: connected)
hook("zmk_physical_layouts_get_selected", lambda *_: 1)
assert call("behavior_handle_commit") == 0
assert writes and all(k.startswith("behavior/local_id/") for k in writes)
writes.clear()
assert call("zmk_endpoints_init") == 0 and route() == 2
if STUDIO:
    assert call("zmk_rpc_init") == 0
    lower(15)
    assert call("zmk_studio_core_get_lock_state") == 0
    cable(2, 2)  # powered without HID
    cable(3, 1)  # configured
    assert rpc(get_keymap=True).meta.simple_error == 1
    lower(15)  # Lower+D
    assert call("zmk_studio_core_get_lock_state") == 1
    layouts = rpc(get_physical_layouts=True).keymap.get_physical_layouts
    assert len(layouts.layouts) == 1 and len(layouts.layouts[0].keys) == 42
    keymap = rpc(get_keymap=True).keymap.get_keymap
    assert [len(l.bindings) for l in keymap.layers] == [42] * 3
    kp = keymap.layers[0].bindings[1].behavior_id
    assert kp > 0
    result = rpc(
        set_layer_binding={
            "layer_id": 0,
            "key_position": 1,
            "binding": {"behavior_id": kp, "param1": 0x7001D},
        }
    )
    assert (
        result.keymap.HasField("set_layer_binding")
        and result.keymap.set_layer_binding == 0
    )
    assert rpc(check_unsaved_changes=True).keymap.check_unsaved_changes
    assert rpc(save_changes=True).keymap.save_changes.ok
    assert writes["keymap/l/0/1"] == struct.pack("<HI", kp, 0x7001D)
    assert writes["physical_layouts/selected"] == b"\x01"
    reports.clear()
    for down in (1, 0):
        assert call("zmk_keymap_position_state_changed", 0, 1, down) == 0
    assert reports == [bytes([0, 0, 29]) + bytes(5), bytes(8)]
    print(
        "Studio RPC locked, unlocked, read 42-key layout and layers, remapped Q to Z and saved to mock settings"
    )
else:
    cable(2, 2)
    cable(3, 1)
    reports.clear()
    lower(15)
    assert not reports and "rpc_main" not in symbols
writes.clear()
reports.clear()
lower(14)  # Lower+S
assert route() == 2
if STUDIO:
    assert call("zmk_studio_core_get_lock_state") == 0
assert reports == [bytes(8), bytes(12)]
cable(5, 2)
cable(6, 2)
connected = False
cable(6, 1)
connected = True
cable(6, 2)
lower(13)  # Lower+A
assert route() == 1
cable(1, 0)  # bus reset
cable(3, 1)
lower(14)
assert route() == 2
cable(4, 2)
cable(3, 1)
assert not writes
print(
    "USB priority, explicit BLE, suspend/resume, keyboard fallback, replug and no preference writes passed"
)


if not STUDIO:
    sys.exit(0)

# Stop draining Studio during a large response. RPC must abort, freeing the
# transport, and the dedicated recovery thread must still use its own FIFO.
lower(15)
delays.clear()
stalled = True
assert rpc(get_keymap=True) is None and len(delays) == 100
if RECOVERY:
    execute("restart", b"RESTART", 0)
    execute("bootloader", b"UF2", 0x57)
print("Stalled Studio response bounded")
