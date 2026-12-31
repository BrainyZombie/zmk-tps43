"""Mutations that must be rejected before a UF2 could be considered."""
from pathlib import Path
from struct import pack_into
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from verify import ROOT, unpack_uf2, START, LIMIT

good = (ROOT/'build/pad/zephyr/zmk.uf2').read_bytes()
def reject(data):
    try:
        unpack_uf2(data)
    except ValueError:
        return
    raise RuntimeError('accepted invalid UF2')

for offset, bad in [(0,0),(8,0),(12,0),(12,0x25000),(12,LIMIT),(12,0x90000),
                    (12,0xf4000),(12,0x10001000),(16,512),(20,42),(24,0),(28,0),
                    (32,0x20000000),(36,START),(36,0xf4001),(508,0),
                    (len(good)-512+12,START)]:
    data=bytearray(good)
    pack_into('<I',data,offset,bad)
    reject(data)
reject(good[:-1])
reject(good+good+good)
print('18 corrupt or out-of-range UF2 cases rejected')
