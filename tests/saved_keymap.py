"""Restore a synthetic Studio remap with or without the Studio USB service."""

import struct

from chords import call, hook, m, reports, symbols

# The settings read callback is supplied by the test, every loader is linked ARM.
symbols["mock_read"] = 0x21000


def read(_, buf, length):
    assert length == len(value)
    m.mem_write(buf, value)
    return length


hook("mock_read", read)
for handler, key, value in [
    ("behavior_handle_set", b"local_id/73", b"key_press"),
    ("behavior_handle_set", b"local_id/74", b"studio_unlock"),
    ("keymap_handle_set", b"l/0/1", struct.pack("<HI", 73, 0x7001D)),
]:
    m.mem_write(0x20039000, key + b"\0")
    assert call(handler, 0x20039000, len(value), symbols["mock_read"] | 1) == 0, key
assert call("keymap_handle_commit") == 0
m.mem_write(symbols["current_instance"], b"\x01")
for down in (1, 0):
    assert call("zmk_keymap_position_state_changed", 0, 1, down) == 0
assert reports == [bytes([0, 0, 29]) + bytes(5), bytes(8)]
print("Linked saved behavior IDs and Q to Z remap restored from mock settings")
