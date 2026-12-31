"""Execute linked Cortex-M4 code from run_trace to bt_gatt_notify_cb.
Mocks clock, RTOS readiness/current thread, connected endpoint and Bluetooth.
No startup, controller, radio, pairing, or Mac is emulated.
"""
from pathlib import Path
from struct import unpack
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_CPU_ARM_CORTEX_M4, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)
ROOT=Path(__file__).resolve().parents[1]
CONN=0x20038000
STOP=0xf0000

def execute(stage,trace,sec=2,mtu=247,keyboard=True,fail_at=None):
    cpu=Uc(UC_ARCH_ARM, UC_MODE_THUMB|UC_MODE_MCLASS)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
    cpu.mem_map(0,0x100000)
    cpu.mem_map(0x20000000,0x40000)
    with (ROOT/'build'/stage/'zephyr/zmk.elf').open('rb') as f:
        elf=ELFFile(f)
        for part in elf.iter_segments():
            if part["p_type"]=="PT_LOAD" and part["p_filesz"]:
                cpu.mem_write(part["p_vaddr"],part.data())
        syms={s.name:s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    cpu.mem_write(syms['current_instance'],b'\x02') # ZMK_TRANSPORT_BLE
    touch=syms['attr_lab02_touch']+8*20
    key=syms.get('attr_lab04_keyboard',0)+8*20
    packets=[]
    time=0
    failed=False
    def mock(cpu,addr,size,name):
        nonlocal time,failed
        arg=cpu.reg_read(UC_ARM_REG_R0)
        arg1=cpu.reg_read(UC_ARM_REG_R1)
        value=0
        if name=='zmk_ble_active_profile_conn': value=CONN
        elif name=='bt_conn_get_security': value=sec
        elif name=='bt_gatt_get_mtu': value=mtu
        elif name=='bt_gatt_is_subscribed': value=int(arg1==touch or (arg1==key and keyboard))
        elif name=='k_uptime_get': value=time
        elif name=='z_impl_k_sleep': time+=8
        elif name=='k_msleep.isra.0': time+=arg
        elif name=='z_impl_device_is_ready': value=1
        elif name=='z_impl_k_sched_current_thread_query': value=0x20037000
        elif name=='bt_gatt_notify_cb':
            assert arg==CONN
            attr,data,n=unpack('<IIH',cpu.mem_read(arg1+4,10))
            assert attr in (touch,key)
            if len(packets)==fail_at and not failed:
                failed=True
                value=-5
            else:
                packets.append((time,attr==key,bytes(cpu.mem_read(data,n))))
        cpu.reg_write(UC_ARM_REG_R0,value&0xffffffff)
        cpu.reg_write(UC_ARM_REG_R1,0)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    for name in ('zmk_ble_active_profile_conn','bt_conn_get_security','bt_gatt_get_mtu',
                 'bt_gatt_is_subscribed','k_uptime_get','z_impl_k_sleep','k_msleep.isra.0',
                 'z_impl_device_is_ready','z_impl_k_sched_current_thread_query','bt_gatt_notify_cb',
                 'bt_conn_unref','sys_clock_elapsed'):
        address=syms[name]&~1
        cpu.hook_add(UC_HOOK_CODE,mock,user_data=name,begin=address,end=address)
    cpu.reg_write(UC_ARM_REG_SP,0x2003f000)
    cpu.reg_write(UC_ARM_REG_LR,STOP|1)
    cpu.reg_write(UC_ARM_REG_R0,trace)
    from unicorn import UC_HOOK_MEM_INVALID
    cpu.hook_add(UC_HOOK_MEM_INVALID, lambda c,a,x,n,v,u: print(stage,trace,hex(x),hex(c.reg_read(UC_ARM_REG_PC)),hex(c.reg_read(UC_ARM_REG_LR))))
    cpu.emu_start(syms['run_trace'],STOP,count=1_000_000)
    assert cpu.reg_read(UC_ARM_REG_PC)==STOP
    return cpu.reg_read(UC_ARM_REG_R0),packets

if __name__=='__main__':
    reference=(ROOT/'build/frames.bin').read_bytes()
    offset=0
    for t,end in enumerate((108,108,108,108,68,68,180,108)):
        length=(end+3)*(38 if t in (4,5,6) else 29)+11
        for stage in ('pad','combo'):
            rc,packets=execute(stage,t)
            if t==7 and stage=='pad':
                assert rc and not packets
                continue
            assert rc==0,(stage,t,rc,len(packets))
            inputs=[p for _,k,p in packets if not k]
            assert b''.join(inputs[:end+4])==reference[offset:offset+length],(stage,t)
            assert len(inputs)>end+4 and all(len(p)==11 for p in inputs[end+4:])
            keys=[(ms,p) for ms,k,p in packets if k]
            if t==7:
                assert keys==[(320,bytes.fromhex('00000e0000000000')),(384,bytes(8))],keys
                assert sum(320<ms<384 for ms,k,p in packets if not k)==7
            else:
                assert not keys
        offset+=length
    for opts in (dict(sec=1),dict(mtu=23),dict(keyboard=False)):
        rc,packets=execute('combo',7,**opts)
        assert rc and not packets
    rc,packets=execute('combo',7,fail_at=45)
    assert rc and [p[2] for _,k,p in packets if k]==[14,0] and len(packets[-1][2])==11
    print("ARM emulation passed: 7 traces on both images, ZMK K down/up at simulated 320/384 ms, 7 intervening frames")
    print("Rejected pad overlap, low security, short MTU and missing keyboard CCC. Released K on injected touch failure.")
