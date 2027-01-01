"""Validate a lab UF2 before considering a flash."""
from pathlib import Path
from struct import unpack_from
import hashlib
import sys

def verify(image, ble=False):
    start, limit = 0x26000, (0x86000 if ble else 0x46000)
    count, remainder = divmod(len(image), 512)
    if not count or remainder or start + count*256 > limit:
        raise ValueError("Unexpected image length")
    for i in range(count):
        offset = i * 512
        header = unpack_from("<8I", image, offset)
        expected = (0x0A324655, 0x9E5D5157, 0x2000, start + i*256,
                    256, i, count, 0xADA52840)
        if header != expected or unpack_from("<I", image, offset+508)[0] != 0x0AB16F30:
            raise ValueError(f"Invalid UF2 block {i}, header {header}")
    sp, pc = unpack_from("<II", image, 32)
    end = start+count*256
    if not (0x20000008 < sp <= 0x20040000 and sp % 8 == 0 and
            start < pc < end and pc & 1):
        raise ValueError("Invalid application vectors")
    print(f"{count} verified blocks, {start:#x}..{end-1:#x}, SP={sp:#x}, reset={pc:#x}")
    print(hashlib.sha256(image).hexdigest())

if __name__ == "__main__":
    verify(Path(sys.argv[1]).read_bytes(), sys.argv[2:] == ["--ble"])
