#![no_std]
#![no_main]
mod ble;
mod diag;
use corne_ble as traces;

use ble_hid::GattSink;
use bridge_core::ReportSink;

use embassy_nrf::{
    config::{Config, Debug, HfclkSource},
    interrupt,
    interrupt::{InterruptExt, Priority},
};
use embassy_time::{Duration, Ticker, Timer, with_timeout};
use embassy_usb::class::cdc_acm;
use personality_magic_trackpad::Encoder;
use platform_nrf52840::{UsbDriver, boot};
use static_cell::StaticCell;
use traces::{HEIGHT, STEP_MS, Trace, WIDTH};
use usb_support::{DeviceState, now_ms};

static DEVICE_STATE: DeviceState = DeviceState::new();
static USB: DeviceState = DeviceState::new();
type Serial = cdc_acm::CdcAcmClass<'static, UsbDriver>;

async fn play(trace: Trace, with_key: bool, encoder: &mut Encoder) -> bool {
    let session = DEVICE_STATE.host_session();
    let mut sink = GattSink::new(&ble::INPUT, &DEVICE_STATE);
    let mut tick = Ticker::every(Duration::from_millis(STEP_MS));
    let mut ok = true;
    let mut key_down = false;
    // Report 0x31 is a keyboard on the same encrypted GATT connection.
    let release = [0x31, 0, 0, 0, 0, 0, 0, 0, 0];
    for i in 0..trace.steps() {
        if session != DEVICE_STATE.host_session() {
            encoder.reset();
            return false;
        }
        for report in encoder.encode(&trace.frame(i), now_ms()) {
            ok &= sink.send(&report).await;
        }
        if !ok {
            break;
        }
        if with_key && i == 40 {
            // HID usage 0x0e, K. No keystrokes except on an explicit overlap command.
            key_down = sink.send(&[0x31, 0, 0, 0x0e, 0, 0, 0, 0, 0]).await;
            ok &= key_down;
        }
        if key_down && i == 48 {
            key_down = !sink.send(&release).await;
            ok &= !key_down;
        }
        if !ok {
            break;
        }
        tick.next().await;
    }
    let lifts = encoder.encode(&Default::default(), now_ms());
    'retry: loop {
        if session != DEVICE_STATE.host_session() {
            encoder.reset();
            return false;
        }
        if key_down {
            key_down = !sink.send(&release).await;
        }
        if key_down {
            ok = false;
            Timer::after_millis(25).await;
            continue;
        }
        for report in &lifts {
            if !sink.send(report).await {
                ok = false;
                Timer::after_millis(25).await;
                continue 'retry;
            }
        }
        break;
    }
    while session == DEVICE_STATE.host_session() {
        Timer::after_millis(STEP_MS).await;
        let Some(report) = encoder.idle_report(now_ms()) else {
            break;
        };
        if !sink.send(&report).await {
            break;
        }
    }
    ok
}

#[cfg(feature = "console-first")]
static START_RADIO: embassy_sync::signal::Signal<
    embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex,
    (),
> = embassy_sync::signal::Signal::new();

async fn console(mut port: Serial) {
    let mut buf = [0; 64];
    let mut encoder = Encoder::new(WIDTH, HEIGHT);
    loop {
        port.wait_connection().await;
        let Ok(len) = port.read_packet(&mut buf).await else {
            continue;
        };
        let cmd = &buf[..len];
        let linked = DEVICE_STATE.is_configured() && !DEVICE_STATE.is_suspended();
        let mut diagnostic = heapless::String::<64>::new();
        let reply: &[u8] = match cmd {
            b"pad diag\n" => {
                diag::report(&mut diagnostic);
                diagnostic.as_bytes()
            }
            b"pad status\n" => match (cfg!(feature = "keyboard"), linked) {
                (true, true) => b"corne-combo-v1 linked\n",
                (true, false) => b"corne-combo-v1 waiting\n",
                (false, true) => b"corne-ble-v1 linked\n",
                (false, false) => b"corne-ble-v1 waiting\n",
            },
            #[cfg(feature = "console-first")]
            b"pad start\n" => {
                START_RADIO.signal(());
                b"starting BLE\n"
            }
            b"pad bootloader\n" => boot::reboot_to_bootloader(),
            b"pad pair\n" => boot::reboot_into_pairing(),
            _ if !linked => b"no BLE link\n",
            _ => {
                let overlap = cfg!(feature = "keyboard") && cmd == b"pad overlap\n";
                let trace = if overlap {
                    Some(Trace::Scroll)
                } else {
                    Trace::parse(cmd)
                };
                if let Some(trace) = trace {
                    if play(trace, overlap, &mut encoder).await {
                        b"queued\n"
                    } else {
                        b"interrupted\n"
                    }
                } else {
                    b"unknown\n"
                }
            }
        };
        let _ = with_timeout(Duration::from_millis(300), port.write_packet(reply)).await;
    }
}

#[embassy_executor::main]
async fn main(spawner: embassy_executor::Spawner) {
    let mut config = Config::default();
    config.hfclk_source = HfclkSource::ExternalXtal;
    config.debug = Debug::NotConfigured;
    config.time_interrupt_priority = Priority::P2;
    config.gpiote_interrupt_priority = Priority::P2;
    let p = embassy_nrf::init(config);
    interrupt::USBD.set_priority(Priority::P2);
    diag::init();
    let mut boot = boot::Boot::new(p.WDT);
    boot.start_watchdog(Duration::from_secs(12));
    spawner.spawn(watchdog().expect("watchdog"));
    let pairing = boot.take_bluetooth_request() == Some(true);
    let radio = ble::radio::radio_peripherals!(p);
    // This build has no USB HID interface. CDC is only a bench trigger.
    #[cfg(feature = "console-first")]
    Timer::after_millis(500).await;
    let config = usb_support::console_usb_config("CORNEBLE0001", "Corne BLE Test Console");
    let mut builder = usb_transport::builder(platform_nrf52840::usb_driver(p.USBD), config, &USB);
    static CDC: StaticCell<cdc_acm::State> = StaticCell::new();
    let port = Serial::new(&mut builder, CDC.init(cdc_acm::State::new()), 64);
    spawner.spawn(radio_task(spawner, radio, pairing).expect("radio task"));
    embassy_futures::join::join3(
        platform_nrf52840::vbus::poll(),
        usb_transport::run(builder.build(), &USB),
        console(port),
    )
    .await;
}
#[embassy_executor::task]
async fn watchdog() -> ! {
    boot::feed_watchdog().await
}
#[embassy_executor::task]
async fn radio_task(spawner: embassy_executor::Spawner, radio: ble::radio::Radio, pairing: bool) {
    // Hold off on MPSL and advertising until the bench operator has a working
    // serial connection. This also avoids losing pairing time to USB approval.
    #[cfg(feature = "console-first")]
    START_RADIO.wait().await;
    Timer::after_millis(900).await;
    diag::mark(2);
    ble::run(spawner, radio, pairing).await;
}
#[panic_handler]
fn panic(info: &core::panic::PanicInfo) -> ! {
    diag::panic(info)
}
#[cortex_m_rt::exception]
unsafe fn HardFault(frame: &cortex_m_rt::ExceptionFrame) -> ! {
    diag::reset(frame.pc())
}
#[cortex_m_rt::exception]
unsafe fn DefaultHandler(irq: i16) {
    diag::reset(0xdead0000 | irq as u16 as u32)
}
