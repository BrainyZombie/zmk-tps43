"""One explicit request to the ZMK lab CDC interface. No OS input generation."""
import argparse
from pathlib import Path
import plistlib
import subprocess
import time
import serial
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parent
TRACES = ('scroll','reverse','spread','pinch','left','right','peek','overlap')


def walk(node):
    yield node
    for child in node.get('IORegistryEntryChildren', []):
        yield from walk(child)


def find_console():
    raw = subprocess.check_output(['ioreg','-a','-r','-c','IOUSBHostDevice','-l','-w0'])
    devices = [n for n in plistlib.loads(raw) if n.get('USB Product Name')=='ZMK Lab Console'
               and n.get('idVendor')==0x1209 and n.get('idProduct')==3]
    if len(devices)!=1:
        raise SystemExit('Expected exactly one ZMK Lab Console')
    tree = list(walk(devices[0]))
    if any(n.get('bInterfaceClass')==3 for n in tree):
        raise SystemExit('Unexpected USB HID')
    ports = [n['IOCalloutDevice'] for n in tree if 'IOCalloutDevice' in n]
    if len(ports)!=1 or not ports[0].startswith('/dev/cu.usbmodem'):
        raise SystemExit('Ambiguous CDC port')
    if not any(p.device==ports[0] and p.product=='ZMK Lab Console' and (p.vid,p.pid)==(0x1209,3)
               for p in list_ports.comports()):
        raise SystemExit('Port identity mismatch')
    print(f"USB {devices[0]['locationID']:#010x}, CDC only")
    return ports[0]


def transact(port, command):
    packet = ('lab '+command+'\n').encode('ascii')
    if port.write(packet)!=len(packet):
        raise SystemExit('Incomplete write')
    answer = port.readline()
    if not answer.endswith(b'\n'):
        raise SystemExit('Missing response')
    return answer.decode('ascii').strip()


def focused():
    try:
        stamp, window = (ROOT/'build/focus.txt').read_text().split()
        return window in ('A','B') and 0<=time.time()-float(stamp)<0.15
    except (ValueError,OSError):
        return False


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',nargs='?',default='status',choices=('status','pair','restart','bootloader',*TRACES))
    args=parser.parse_args()
    with serial.Serial(find_console(),115200,timeout=4,write_timeout=1) as port:
        time.sleep(.12)
        state=transact(port,'status')
        print(state)
        if not state.startswith(('lab2 pad ','lab2 combo ')):
            raise SystemExit('Wrong image')
        if args.command=='status':
            return
        fields=dict(item.split('=') for item in state.split()[2:])
        if args.command in ('restart','bootloader'):
            print(transact(port,args.command))
            return
        if args.command=='pair':
            if fields['profile']!='0':
                raise SystemExit('Already bonded')
            print(transact(port,'pair'))
            return
        if int(fields['sec'])<2 or fields['touch']!='1' or fields['profile']!='1':
            raise SystemExit('Need an encrypted trackpad subscription')
        if args.command=='overlap' and (fields['keyboard']!='1' or not state.startswith('lab2 combo ')):
            raise SystemExit('Need the combined keyboard subscription')
        for _ in range(4):
            if not focused():
                raise SystemExit('Focus the ZMK Probe and keep the pointer inside it')
            time.sleep(.04)
        if not focused():
            raise SystemExit('Focus changed')
        result=transact(port,'play '+args.command)
        print(args.command,result)
        if result!='queued':
            raise SystemExit(1)


if __name__ == '__main__':
    main()
