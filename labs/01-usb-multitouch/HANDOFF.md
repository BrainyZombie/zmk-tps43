# Corne experiment 1 results and experiment 2 brief

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

**One nRF52840 delivered native macOS multitouch and keyboard input simultaneously over one BLE pairing.** This is a Rust firmware result. The next experiment is to reproduce it using ZMK and Zephyr's own Bluetooth stack.

## What ran on the hardware

On 1 January 2027, the user chose the detached **left** controller. The right TPS43 half, unopened spare and existing `corne-zmk` repository were left alone. The controller reports `nRF52840-nicenano`, UF2 0.6.0, S140 6.1.1. Its PCB vendor is unconfirmed. Double reset (RST to GND twice) mounted NICENANO. The tested Rust applications start at 0x26000 and leave the existing S140 and bootloader regions intact. There is no need to update either for this result.

| Stage on macOS 27.2.1 | Observation | Evidence |
|---|---|---|
| USB, trackpad alone | Apple multitouch driver, precise scroll, continuous pinch and interactive three-finger Spaces transitions | USB events |
| BLE, trackpad alone | Native AppleMultitouchTrackpadHIDEventDriver, 47 precise scroll events each way, 46 spread and 45 pinch events. Partial swipe reversed before a Space change. Full swipes changed Spaces both ways. | BLE HID, events |
| BLE, keyboard added to the old bond | Mac retained only the three old interfaces. Scroll worked, K did not. | Old bond, trial |
| BLE, fresh combined pairing | Keyboard and trackpad shared the same BLE location. Three moving scroll events arrived between K-down and K-up. | HID, events |
| BLE, automatic restart with combined bond | Auto-reconnected without a host start command. 12 moving samples before K, 4 during the 59.88 ms press and 29 after. 47 precise events each direction, 45 spread and 46 pinch events. The adjacent Space became visible for 0.975 s during reversal. Two full switches followed. | HID, focused trial, complete log including interrupted trial |

The Mac used native drivers. USB supplied power and deliberate serial triggers during BLE trials and exposed no USB HID. The AppKit window only observed events. Neither script nor window translates input. This proves the protocol with synthetic contacts and a programmed K press. It does not establish physical matrix or TPS43 behavior, battery operation, split transport, or ZMK compatibility.

## Reference files

Everything is under `labs/01-usb-multitouch`. Keep this directory as the reference.

- [Detailed record](README.md), final installed Rust image, [image checker](verify.py). SHA-256 of the installed image is `26e65c9393dc3efc6ac6b4cc5d2e3bea75402d4b6e01391867890fc7ec958deb`. This is the test fallback. The old keyboard export in `recovery/` is private and has never been restore-tested.
- [Synthetic paths](src/lib.rs), [USB baseline](src/main.rs), [BLE triggers and key timing](ble/src/main.rs), [single-link server](ble/src/ble/mod.rs), [watchdog diagnostics](ble/src/diag.rs), [changes to upstream](ble/lab.patch). Rust uses TrouBLE 0.8.0 with Nordic SDC and MPSL 0.4.0.
- [Pinned ELAN source](https://github.com/coelacant1/ELAN-Magic-Trackpad/tree/1852a569828aa1f690b21d7665c845a558c07474) is in `vendor/elan`. [BLE build](ble/build.sh) creates the patched tree at `vendor/ble-elan`. Inspect `crates/ble-hid/src/{table,magic_trackpad,attributes,reports}.rs` and `crates/personality-magic-trackpad/src/{descriptors,features,encoder,report,clock}.rs` there. Use the BLE report map, which has different lengths and feature declarations from USB. The reference is GPL-3.0. Keep its licensing in mind when designing the implementation.
- [Trigger CLI](pad.py), [AppKit receiver](probe/main.m), [log analyzer](probe/check.py). Run `python3 probe/check.py results/auto-combined.log` to check the reference. The CLI checks the lab console's USB identity. Adapt a copy for ZMK. The receiver overwrites `build/events.log` on launch, so copy each trial into a distinct results directory.
- [Build USB](build.sh), [build BLE](ble/build.sh), [memory map](ble/memory.x). The USB source in the reference project targets XIAO and starts at 0x1000. Do not use its stock binary on this controller.

## What to try next

1. Work in a new sibling directory such as `labs/02-zmk-multitouch`. Keep the working Rust experiment and the existing Corne repo unchanged. Verify the actual board target, partitions and generated Zephyr configuration before flashing. Prior tests used the detached left board. Coordinate physical resets, pairing and focus with the user. No physical sensor is needed.
2. Use ZMK's keyboard pipeline and Zephyr BLE. Reproduce the three observed HID services in order (management, multitouch and actuator), then add a keyboard service on the same encrypted link. The lab used keyboard ID 0x31, touch ID 0x02 and the Apple trackpad PnP identity. Review ZMK's existing HID IDs, DIS, service order, notification lengths, negotiated MTU, feature reads/writes, timestamps and contact lifts. Zephyr support for this service combination remains an experiment.
3. Trigger deliberate synthetic traces, with no automatic key injection. Confirm the target test window is active before initiating overlap. Test scroll, pinch/spread, partial reversal, both full swipes, key down/up during motion and reconnection. Verify BLE transport and native macOS driver binding independently of firmware queue acknowledgments. Record failures too. Use a distinct lab identity or refresh only the test bond after a service table change.
4. Keep physical split and sensor integration for the subsequent milestone. The existing Corne configuration makes the right half central. A future split build needs the inter-half connection in addition to the single pairing with the Mac.

The Rust v2 diagnostic stalled in MPSL initialization directly after UF2 handoff and recovered on watchdog reset. The v3 shared CLOCK_POWER handler addressed the issue in our tests. See [upstream discussion](https://github.com/alexmoon/nrf-sdc/pull/119). Do not assume Zephyr needs that Rust-specific change. Finder reported -36 on reboot even during successful transfers. Always verify the post-flash identity and behavior. Keyboard Setup Assistant was dismissed without selecting a layout. The inherited manufacturer string was DellTrackpad DIY.
