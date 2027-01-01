// Use the pinned GATT session and radio implementation, excluding the sensor,
// XIAO LEDs, GPIO, and the reference USB HID and gesture translation paths.
#[path = "../../../vendor/ble-elan/boards/nrf52840/src/ble/connection.rs"]
mod connection;
#[path = "../../../vendor/ble-elan/boards/nrf52840/src/ble/radio.rs"]
pub mod radio;
#[path = "../../../vendor/ble-elan/boards/nrf52840/src/ble/session.rs"]
mod session;

use ble_hid::{Bonds, Hid, InputQueue, MAX_ATTRIBUTES, MagicTrackpadReports, Table, TableMemory};
use embassy_executor::Spawner;
use embassy_sync::{blocking_mutex::raw::CriticalSectionRawMutex, signal::Signal};
use personality_magic_trackpad::{Handshake, Requests, Surface};
use static_cell::StaticCell;
use trouble_host::prelude::*;

mod led {
    use core::sync::atomic::{AtomicBool, Ordering};
    static PAIRING: AtomicBool = AtomicBool::new(false);
    pub fn set_pairing(on: bool) {
        PAIRING.store(on, Ordering::Relaxed)
    }
    pub fn is_pairing() -> bool {
        PAIRING.load(Ordering::Relaxed)
    }
}
const CONNECTIONS_MAX: usize = 1;
type Server = AttributeServer<
    'static,
    CriticalSectionRawMutex,
    DefaultPacketPool,
    MAX_ATTRIBUTES,
    CONNECTIONS_MAX,
>;
type BleStack = Stack<'static, radio::Ble, DefaultPacketPool>;
type Resources = HostResources<DefaultPacketPool, CONNECTIONS_MAX, 2>;
pub static INPUT: InputQueue = InputQueue::new();
static DISCONNECT: Signal<CriticalSectionRawMutex, ()> = Signal::new();
static HANDSHAKE: Handshake = Handshake::new();

pub async fn run(spawner: Spawner, parts: radio::Radio, pairing: bool) {
    static RES: StaticCell<Resources> = StaticCell::new();
    static STACK: StaticCell<BleStack> = StaticCell::new();
    static MEM: StaticCell<TableMemory> = StaticCell::new();
    static SERVER: StaticCell<Server> = StaticCell::new();
    static HID: StaticCell<Hid> = StaticCell::new();
    crate::diag::mark(3);
    let (controller, flash) = radio::start(&spawner, parts, true).await;
    crate::diag::mark(8);
    let stack = STACK.init(
        trouble_host::new(controller, RES.init(HostResources::new()))
            .set_random_address(radio::static_random_address())
            .set_io_capabilities(IoCapabilities::NoInputNoOutput)
            .build(),
    );
    crate::diag::mark(9);
    let mut bonds = Bonds::new(flash);
    let stored = bonds.load().await;
    if let Some(saved) = &stored {
        stack
            .add_bond_information(saved.bond.clone())
            .expect("restore bond");
    }
    crate::diag::mark(10);
    let mut table = Table::new();
    ble_hid::add_gap(&mut table).unwrap();
    let hid = HID.init(
        Hid::lab_trackpad(
            &mut table,
            MEM.init(TableMemory::new()),
            cfg!(feature = "keyboard"),
        )
        .unwrap(),
    );
    crate::diag::mark(11);
    let server = SERVER.init(Server::new(table));
    let surface = Surface {
        width: (crate::traces::WIDTH * 100.) as u16,
        height: (crate::traces::HEIGHT * 100.) as u16,
    };
    let reports = MagicTrackpadReports(Requests::new(surface, &HANDSHAKE));
    let sess = session::Session::new(
        hid,
        reports,
        session::Stored {
            bonds,
            stored,
            pairing_requested: pairing,
        },
    );
    crate::diag::mark(12);
    session::serve(stack, server, sess, core::future::pending()).await;
}
