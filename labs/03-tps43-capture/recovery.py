"""Check the two private exports and extract a right-app-only recovery candidate offline."""
import hashlib
from pathlib import Path
import struct
from verify import START, FAMILY, blocks, check, vectors

root=Path(__file__).resolve().parent/'private'
info=(root/'INFO_UF2.TXT').read_text()
for field in ('UF2 Bootloader 0.6.0 ', 'Board-ID: nRF52840-nicenano', 'SoftDevice: S140 version 6.1.1'):
    check(field in info,field)
image=(root/'original.uf2').read_bytes()
check(image==(root/'second.uf2').read_bytes(), "export mismatch")
raw=blocks(image,0x1000,0xad000,0x239a00b3)
check(len(raw)==0xac000,'export extent')
app=raw[START-0x1000:]
check(b'Corne TPS43' in app,'wrong app')
# Original ZMK flash_area table (four entries with the same flash device pointer).
idx=app.index(struct.pack('<II',0xec000,0x8000))
dev=struct.unpack_from('<I',app,idx-8)[0]
layout=[(0,START),(START,0xc6000),(0xec000,0x8000),(0xf4000,0xc000)]
table=b''.join(struct.pack('<IIII',i,addr,size,dev) for i,(addr,size) in enumerate(layout))
check(app.count(table)==1,'unexpected flash area table')
end=0x6e000
program=app[:end-START]
check(all(v==255 for v in app[end-START:]),'unexpected data after app')
check(all(any(v!=255 for v in program[i:i+4096]) for i in range(0,len(program),4096)), 'page hole')
vectors(program)
out=bytearray()
n=len(program)//256
for i in range(n):
    out+=struct.pack('<8I',0xa324655,0x9e5d5157,0x2000,START+256*i,256,i,n,FAMILY)
    out+=program[i*256:i*256+256]+bytes(220)+struct.pack('<I',0xab16f30)
check(blocks(out,START,end)==program,'restore image mismatch')
target=root/'right-application.uf2'
if not target.exists():
    with target.open('xb') as f:
        f.write(out)
check(target.read_bytes()==out,'existing recovery differs')
print('Right nice!nano UF2 0.6.0 S140 6.1.1. Two matching exports 0x1000..0xacfff.')
print('Original ZMK table: app 0x26000..0xebfff, storage 0xec000..0xf3fff, boot 0xf4000..0xfffff.')
print('Right application-only candidate 0x26000..0x6dfff matches export. Restore untested.')
print('App-only SHA256',hashlib.sha256(out).hexdigest())
