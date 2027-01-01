#![no_std]
#![no_main]

use core::sync::atomic::{AtomicU32, Ordering};
use corne_pad::{HEIGHT, STEP_MS, Trace, WIDTH};
use embassy_futures::join::join;
use embassy_nrf::config::{Config, Debug, HfclkSource};
use embassy_time::{Duration, Ticker, Timer, with_timeout};
use embassy_usb::class::{
    cdc_acm,
    hid::{self, HidWriter, ReportId, RequestHandler},
};
use embassy_usb::control::OutResponse;
use personality_magic_trackpad as mt;
use platform_nrf52840::UsbDriver;
use static_cell::StaticCell;
use usb_support::{DeviceState, hid_config, now_ms};

static USB: DeviceState = DeviceState::new();
static FEATURE_SESSION: AtomicU32 = AtomicU32::new(u32::MAX);
type Writer = HidWriter<'static, UsbDriver, 64>;
type Console = cdc_acm::CdcAcmClass<'static, UsbDriver>;

// Only acknowledge the emulated battery read and haptics. Refuse device
// management writes including pairing records and firmware updates.
struct Battery;
impl RequestHandler for Battery {
    fn get_report(&mut self, id: ReportId, buf: &mut [u8]) -> Option<usize> {
        if id != ReportId::In(0x90) {
            return None;
        }
        buf.get_mut(..3)?.copy_from_slice(&mt::BATTERY_REPORT);
        Some(3)
    }
}
struct Haptics;
impl RequestHandler for Haptics {
    fn set_report(&mut self, id: ReportId, _: &[u8]) -> OutResponse {
        match id {
            ReportId::Out(0x53) | ReportId::Feature(0x22 | 0x23) => OutResponse::Accepted,
            _ => OutResponse::Rejected,
        }
    }
}
struct Touch(mt::Requests<'static>);
impl RequestHandler for Touch {
    fn get_report(&mut self, id: ReportId, buf: &mut [u8]) -> Option<usize> {
        let len = self.0.get_report(id, buf)?;
        FEATURE_SESSION.store(USB.host_session(), Ordering::Relaxed);
        Some(len)
    }
    fn set_report(&mut self, id: ReportId, data: &[u8]) -> OutResponse {
        self.0.set_report(id, data)
    }
}

async fn send(writer: &mut Writer, report: &[u8]) -> bool {
    matches!(
        with_timeout(Duration::from_millis(60), writer.write(report)).await,
        Ok(Ok(()))
    )
}

async fn play(trace: Trace, writer: &mut Writer, encoder: &mut mt::Encoder) -> bool {
    let session = USB.host_session();
    let suspend = USB.suspend_count();
    let mut tick = Ticker::every(Duration::from_millis(STEP_MS));
    let mut success = true;
    for i in 0..trace.steps() {
        if session != USB.host_session() || suspend != USB.suspend_count() {
            success = false;
            break;
        }
        for report in encoder.encode(&trace.frame(i), now_ms()) {
            if !send(writer, &report).await {
                success = false;
                break;
            }
        }
        if !success {
            break;
        }
        tick.next().await;
    }
    // Always lift, even if a transfer timed out. Repeat missed lifts after
    // resume before accepting another command. Discard them on a new USB host.
    let lifts = encoder.encode(&Default::default(), now_ms());
    'retry: loop {
        for report in &lifts {
            if session != USB.host_session() {
                encoder.reset();
                return false;
            }
            if USB.is_suspended() || !send(writer, report).await {
                success = false;
                Timer::after_millis(40).await;
                continue 'retry;
            }
        }
        break;
    }
    while session == USB.host_session() {
        Timer::after_millis(STEP_MS).await;
        let Some(report) = encoder.idle_report(now_ms()) else {
            break;
        };
        if !send(writer, &report).await {
            break;
        }
    }
    success
}

async fn console(mut cdc: Console, mut writer: Writer) {
    let mut encoder = mt::Encoder::new(WIDTH, HEIGHT);
    let mut buf = [0u8; 64];
    loop {
        cdc.wait_connection().await;
        let Ok(n) = cdc.read_packet(&mut buf).await else {
            continue;
        };
        let input = &buf[..n];
        let ready = USB.is_configured()
            && !USB.is_suspended()
            && FEATURE_SESSION.load(Ordering::Relaxed) == USB.host_session();
        let reply: &[u8] = if input == b"pad status\n" {
            if ready {
                b"corne-usb-v1 feature-read\n"
            } else {
                b"corne-usb-v1 waiting\n"
            }
        } else if let Some(trace) = Trace::parse(input) {
            if !ready {
                b"no feature read\n"
            } else if play(trace, &mut writer, &mut encoder).await {
                b"sent\n"
            } else {
                b"interrupted\n"
            }
        } else {
            b"unknown\n"
        };
        let _ = with_timeout(Duration::from_millis(300), cdc.write_packet(reply)).await;
    }
}

#[embassy_executor::main]
async fn main(_spawner: embassy_executor::Spawner) {
    let mut config = Config::default();
    config.debug = Debug::NotConfigured;
    config.hfclk_source = HfclkSource::ExternalXtal;
    let p = embassy_nrf::init(config);
    let driver = platform_nrf52840::usb_driver(p.USBD);
    let mut builder = usb_transport::builder(driver, mt::usb_config("CORNEPAD0001"), &USB);

    static MANAGEMENT: StaticCell<hid::State> = StaticCell::new();
    static MULTITOUCH: StaticCell<hid::State> = StaticCell::new();
    static ACTUATOR: StaticCell<hid::State> = StaticCell::new();
    static CDC: StaticCell<cdc_acm::State> = StaticCell::new();
    static BATTERY: StaticCell<Battery> = StaticCell::new();
    static HAPTICS: StaticCell<Haptics> = StaticCell::new();
    static TOUCH: StaticCell<Touch> = StaticCell::new();
    static HANDSHAKE: mt::Handshake = mt::Handshake::new();

    let mut battery = hid_config(
        mt::DEVICE_MANAGEMENT_REPORT_DESCRIPTOR,
        Some(BATTERY.init(Battery)),
        8,
    );
    battery.poll_ms = 10;
    HidWriter::<_, 0>::new(&mut builder, MANAGEMENT.init(hid::State::new()), battery);
    let surface = mt::Surface {
        width: (WIDTH * 100.) as u16,
        height: (HEIGHT * 100.) as u16,
    };
    let requests = TOUCH.init(Touch(mt::Requests::new(surface, &HANDSHAKE)));
    let touch = hid_config(mt::MULTITOUCH_REPORT_DESCRIPTOR, Some(requests), 64);
    let writer = Writer::new(&mut builder, MULTITOUCH.init(hid::State::new()), touch);
    let mut actuator = hid_config(
        mt::ACTUATOR_REPORT_DESCRIPTOR,
        Some(HAPTICS.init(Haptics)),
        16,
    );
    actuator.poll_ms = 10;
    HidWriter::<_, 0>::new(&mut builder, ACTUATOR.init(hid::State::new()), actuator);
    let cdc = Console::new(&mut builder, CDC.init(cdc_acm::State::new()), 64);
    join(
        usb_transport::run(builder.build(), &USB),
        console(cdc, writer),
    )
    .await;
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    loop {
        cortex_m::asm::wfi()
    }
}
