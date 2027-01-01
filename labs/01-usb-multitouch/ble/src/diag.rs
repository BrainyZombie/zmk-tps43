// This scratch area lies above the application stack limit in memory.x.
// Validity tag + integers only. Never persist BLE addresses or key material.
use core::fmt::Write;
use core::sync::atomic::{AtomicU32, Ordering};
use embassy_nrf::pac;

const SLOT: *mut u32 = 0x20038000 as *mut u32;
const TAG: u32 = 0x434f524e;
pub static PREV: AtomicU32 = AtomicU32::new(0);
pub static DETAIL: AtomicU32 = AtomicU32::new(0);
pub static REASON: AtomicU32 = AtomicU32::new(0);
pub static STAGE: AtomicU32 = AtomicU32::new(0);
pub fn mark(n: u32) {
    STAGE.store(n, Ordering::Relaxed);
    // SAFETY: aligned dedicated word outside all linked segments, single writer.
    unsafe { SLOT.add(1).write_volatile(n) }
}
pub fn init() {
    REASON.store(pac::POWER.resetreas().read().0, Ordering::Relaxed);
    // SAFETY: boot-time reads from reserved RAM only, data interpreted as raw words.
    unsafe {
        if SLOT.read_volatile() == TAG {
            PREV.store(SLOT.add(1).read_volatile(), Ordering::Relaxed);
            DETAIL.store(SLOT.add(2).read_volatile(), Ordering::Relaxed);
        }
        SLOT.write_volatile(TAG);
        SLOT.add(2).write_volatile(0);
    }
    mark(1);
}
pub fn reset(detail: u32) -> ! {
    unsafe {
        SLOT.add(2).write_volatile(detail);
    }
    cortex_m::peripheral::SCB::sys_reset()
}
pub fn panic(info: &core::panic::PanicInfo) -> ! {
    let code = info
        .location()
        .map(|loc| {
            let hash = loc
                .file()
                .bytes()
                .fold(0u32, |a, x| a.wrapping_mul(31).wrapping_add(x as u32));
            (hash << 16) | (loc.line() & 0xffff)
        })
        .unwrap_or(0xaaaa0000);
    reset(code)
}
pub fn report(out: &mut heapless::String<64>) {
    let get = |x: &AtomicU32| x.load(Ordering::Relaxed);
    let _ = writeln!(
        out,
        "stage={} prev={} detail={:08x} reset={:08x}",
        get(&STAGE),
        get(&PREV),
        get(&DETAIL),
        get(&REASON)
    );
}
