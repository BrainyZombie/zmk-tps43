# Corne USB trackpad experiment

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

The first build runs on the detached left nRF52840 controller. Its bootloader reports nice!nano, board ID `nRF52840-nicenano`, UF2 0.6.0, S140 6.1.1. The exact PCB manufacturer is unknown. Double-tapping RST to GND with USB connected mounted NICENANO before the test. Keep the recovery export private. It may contain device data, and it is not a tested restore image.

## USB milestone, 1 January 2027

The UF2 contains 116 blocks from 0x26000 through 0x2D3FF. SHA-256 is `6b5fcaf0fe7a26783ca88baf0298b8f5aea4e0fa08f3258cf02a50a5b3a5f0eb`. Finder reported -36 during the copy. The controller then reappeared as Magic Trackpad 2. macOS 27.2.1 attached AppleMultitouchTrackpadHIDEventDriver and AppleMultitouchDevice. The USB console confirmed a successful multitouch feature read. The AppKit probe then measured the following USB behavior with synthetic contacts.

| Trace | Observed on the Mac |
| --- | --- |
| Two fingers, vertical | 47 precise scroll events per direction, +253 and −255 points, median interval 16.7 ms |
| Spread and pinch | 46 native magnification events each, with began, changed and ended phases |
| Full three-finger swipes | Two active Space changes, out and back |
| Partial three-finger swipe followed by reversal | The neighboring window appeared for 0.95, 0.97 and 0.95 seconds in three trials, with no committed Space change |

The raw AppKit observations are in the USB log. The test used the desktop and one temporary full-screen Space. The initial Space change was the manual full-screen setup. All movements came from the board. The test did not measure scroll momentum. There was no keyboard or BLE HID in this build.

## Testing

Run `python3 pad.py status` on macOS. This reads the USB driver tree and asks the firmware for status. The lab console is for triggering synthetic contact frames only. It does not translate gestures or inject system events. No contacts are generated on startup.

Choose one command per test with the pointer over the target window. Use `python3 pad.py scroll` or `reverse` on a long document. Try `spread` and `pinch` on an image in Preview. With adjacent desktops and the three-finger Spaces gesture enabled, try `peek` for partial travel and reversal, then `left` or `right` to switch. A “sent” reply confirms report transfer only. Check the on-screen behavior separately.

## Rebuild

Run `./build.sh` from this folder. It uses the experiment-local Rust 1.98.1 toolchain, thumbv7em-none-eabihf, and Python 3. On another machine with rustup, install that toolchain and target in the directories specified by env.sh first. The script only builds, tests and validates the UF2. It never flashes a device.

The firmware uses the [ELAN-Magic-Trackpad](https://github.com/coelacant1/ELAN-Magic-Trackpad/tree/1852a569828aa1f690b21d7665c845a558c07474) GPL-3.0 encoder, descriptors, feature handling, USB and nRF support. This personal test uses the reference project's Apple USB identifiers. Its application starts after S140. Do not load the upstream XIAO binary onto this controller.


## BLE experiments

After the USB build, run `./ble/build.sh`. This prepares a separate copy of the pinned source in `vendor/ble-elan`, applies `ble/lab.patch`, tests the BLE table, and builds two application images. The first image serves only the trackpad. The combined build appends a keyboard HID service (report 0x31) while retaining the original trackpad handles. Both use a single encrypted BLE link and the same lab identity. Only one bond is stored at 0x90000, an erased page in this controller's original application area. Future firmware may overwrite that page. The lab address differs from the original ZMK identity.

USB provides power and a serial test console only on these builds. The command `python3 pad.py --ble status` checks the console and firmware status. With the probe focused, use the same trace names with `--ble`. Only `--ble overlap` requests the K key, pressed and released during a two-finger scroll. The probe records only the test key while it is focused. Look for scroll changes before, between and after K-down and K-up. A queued reply is not proof of macOS delivery. Confirm the native drivers and the logged AppKit events as well. Use `sh probe/build.sh` to rebuild the local test window. It is used for measurement only.

The first BLE-only flash advertised as Corne Pad Lab. The USB test console was missing on the Mac after the reboot. Discovery alone does not prove pairing or trackpad operation. Run `./ble/build.sh console-first` to produce the diagnostic variants that wait for `python3 pad.py --ble start` before starting the radio. The pairing window runs for two minutes. A serial `pair` request reboots to pairing mode, and a serial `bootloader` request reboots to UF2 mode. Use `python3 probe/check.py results/usb-v1.log` to summarize recorded events.

### BLE hardware observations on macOS 27.2.1

The v2 diagnostic firmware retained the startup step across reset. The first radio start after flashing stalled in MPSL initialization at step 3. The watchdog restarted the board. Starting again reached advertising at step 14 and pairing at step 15. The v3 firmware includes a second handler on the shared CLOCK_POWER interrupt for USB events left over from UF2 mode, as described in [nrf-sdc issue 103](https://github.com/alexmoon/nrf-sdc/issues/103). The combined build reached the linked state directly after flashing. Its console protocol still uses v1 identifiers.

The standalone BLE image was `corne-ble-console-v2.uf2`, SHA-256 `d58f7204750fe69291857222b9ddab495b3157f9255642e410155312d5413353`. The Mac Bluetooth panel identified Corne Pad Lab as a Magic Trackpad. IORegistry showed AppleMultitouchTrackpadHIDEventDriver with transport Bluetooth Low Energy. The serial interface was the only USB function. HID listing and AppKit events document 47 precise scroll events in each direction, 46 spread and 45 pinch updates, a partial swipe exposing the adjacent window for 0.95 s with no Space change, and two completed Space changes out and back.

The combined image is `corne-combo-console-v3.uf2`, SHA-256 `e023d9af4087d4d24c7eca117f682975fd139286dcbc2fc660e54560efa226ff`. After changing the service table, reconnection on the standalone bond still showed only three HID interfaces. The first overlap trial scrolled without any K events. The temporary lab pairing was then removed for a clean combined test.

### Combined result

**Passed on one BLE pairing.** The standalone pairing had to be replaced once after adding a fourth HID service. With a fresh combined pairing, macOS registered both AppleMultitouchDevice and the keyboard (usage page 1, usage 6) at the same BLE location. The combined log records 12 moving scroll samples before K-down, 3 while K was held and 30 after K-up. Pinch, spread, partial reversal and both completed Spaces swipes worked on that link.

The final installed image is corne-combo-v3.uf2, SHA-256 `26e65c9393dc3efc6ac6b4cc5d2e3bea75402d4b6e01391867890fc7ec958deb`, from `./ble/build.sh` without console-first. It reconnected after flashing using that same combined bond, before any serial command. The HID listing shows both functions. macOS called the device DellTrackpad DIY in Keyboard Setup Assistant because that manufacturer string comes from the reference. The assistant was quit without choosing a keyboard type.

The first automatic-start trial coincided with another Space change, so it was excluded from the measurements. After closing the wizard, the focused repeat recorded K-down and K-up 59.88 ms apart, with 12, 4 and 29 moving scroll samples before, during and after the press. Both directions produced 47 precise scroll events each. Spread produced 45 native magnification updates and pinch produced 46. The partial reversal exposed the other window for 0.975 seconds without a Space switch. The full swipes changed Spaces out and back. The complete log retains the interrupted trial.

This is a protocol demonstration on the left controller. No Mac software translates input. USB supplies power and deliberate trace commands, and the test window observes normal AppKit events. Real TPS43 sampling, matrix scanning, the split connection, battery-only behavior, and integration into ZMK were outside this test. The right half and the keyboard repository were left untouched.
