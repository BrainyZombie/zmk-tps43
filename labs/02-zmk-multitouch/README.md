# ZMK multitouch lab

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

Experiment 2 uses the detached **left** nRF52840, with no shield, scanner, split or sensor. It is a personal protocol test. See [HANDOFF.md](HANDOFF.md) for measurements and current status.

## Architecture

See [the product architecture and OS switching design](ARCHITECTURE.md) for the proposed split keyboard, live sensor path and Mac/Windows shortcut. This section documents the tested lab build.

The application is ZMK at `603bc3c75759ae59ead26d7e772f91157833a2e8` on ZMK's Zephyr 4.1 fork at `10ba6d0cb38bc3d258775d27982f707599320085`. Zephyr supplies the Bluetooth host, controller (LL_SW_SPLIT), SMP, persistent settings, DIS and battery service. ZMK manages profiles, advertising, reconnects, keymap, behaviors, HID state and endpoint routing. [zmk.patch](zmk.patch) selects the lab's HID-over-GATT implementation and gates new pairing. The patch only applies to this workspace's dependency checkout.

- [hog.c](firmware/hog.c) declares three ordered HID services for management, touch and actuator. The combined build appends a fourth for a six-key keyboard. Touch report 2 and keyboard report 0x31 use separate characteristics on one connection. All report values and subscription writes require encryption. The personal lab uses Apple's BLE PnP identity (source 1, 004C/0265/0110), appearance 969 and a lab name. The battery value is synthetic and haptic writes do nothing.
- [protocol.c](firmware/protocol.c) encodes a 150 × 90 mm surface, feature replies, 8 ms samples, 21-bit timestamps, lifts and idle frames. GATT omits report IDs. Two fingers need a 29-byte notification and three need 38 bytes, requiring ATT MTU 32 and 41 respectively.
- The only key-producing command is `overlap`. Frames 40 and 48 raise local ZMK position 0 down and up, through [the keymap](firmware/lab.keymap)'s `&kp K`. The BLE endpoint checks for the expected body before notifying. No keyboard service exists on the pad build.
- [console.c](firmware/console.c) exposes one USB CDC interface. Pairing requires an explicit 120-second window on an empty profile. A saved profile can reconnect at boot. No input is generated automatically. The console accepts local serial requests, so keep it connected only to a trusted host.
- [lab.py](lab.py) checks USB identity, rejects USB HID, obtains status and checks a fresh probe focus indicator before motion. [The AppKit probe](probe/main.m) receives ordinary events in its own views, records only K among keys, and watches visibility and Space changes. Neither program translates, injects or forwards Mac input. Keep focus steady throughout each test.

## Local build on Apple Silicon

Requires Git, uv, CMake, Ninja and Xcode command line tools. The SDK and Python environment are local. `setup.sh` fetches pinned source trees, verifies the SDK archives, and applies the small ZMK patch. Run from this directory.

```sh
./setup.sh
./build.sh pad
./build.sh combo
./test.sh
```

The build scripts never flash. [verify.py](verify.py) checks the configuration, partitions, ELF sections, service order, report references and encryption permissions, binary, vectors and every UF2 block. The test script runs sanitizer checks and the [linked ARM emulator](tests/arm.py). The emulator starts at run_trace with a selected BLE endpoint, mocked time, ready devices and mocked Bluetooth calls. It does not run a real controller or macOS. The optional `./tests/oracle.sh` compares the C output to the sibling Rust experiment's actual encoder using its installed rustc, with all generated files and caches here. Run after test.sh.

## Board and recovery

Only use the confirmed left controller. Its bootloader reported `nRF52840-nicenano`, UF2 0.6.0 and S140 6.1.1. The ZMK target is `nice_nano@2.0.0/nrf52840/zmk`. The exact PCB revision is unconfirmed. The overlay disables external power control, battery sampling and the board-specific REG0 node. The stock board map reserves 0x00000–0x25fff for MBR/S140 and 0xf4000–0xfffff for the bootloader. The lab further restricts code to 0x26000–0x85fff. Stage-specific NVS occupies 0x86000–0x89fff or 0x8a000–0x8dfff. Both avoid the Rust bond page at 0x90000 and original ZMK settings at 0xec000. The installed S140 is preserved and unused by the Zephyr radio.

After confirming the board and authorization, double reset to enter NICENANO. Check INFO_UF2.TXT and verify the image again immediately before copying just one of `build/pad/zephyr/zmk.uf2` or `build/combo/zephyr/zmk.uf2`. Finder can report −36 as the controller reboots. Confirm the stage by serial status. Never mass erase. The Rust fallback is [corne-combo-v3.uf2](../01-usb-multitouch/README.md), SHA-256 `26e65c9393dc3efc6ac6b4cc5d2e3bea75402d4b6e01391867890fc7ec958deb`. It restores the tested Rust app only. No full recovery export is needed.

## Deliberate tests

1. Run `source env.sh` and `python lab.py status`. For an empty profile, run `python lab.py pair` and connect to **ZMK Pad Lab** or **ZMK Combo Lab** in Bluetooth Settings. Each topology has its own static identity and one bond. Existing Rust and normal Corne pairings can remain untouched.
2. Check status for profile 1, security at least 2, sufficient MTU and touch subscription. The interval field uses units of 1.25 ms. Check `python recognition.py pad` or `python recognition.py combo` for native drivers and shared BLE location. The combined image should also show keyboard 1.
3. Run `open "build/ZMK Probe.app" --args --spaces` for desktop A and full-screen B. Use two adjacent test Spaces. Keep the pointer in the focused probe, hands off modifiers. Send one deliberate command per test from an agent or delayed terminal, e.g. `sleep 4 && python lab.py scroll` and return focus to the probe. Commands are scroll, reverse, spread, pinch, peek, left, right, and combo-only overlap. Peek moves partway and returns. On this Mac we started in full-screen B and used peek, left, then right. Verify correct focus before each direction. A queued response only means the board accepted the reports.
4. Copy build/events.log to a unique file under results before relaunching the probe. Run `python probe/check.py results/TRIAL.log`. Check phase continuity, precision and sign, nonzero movement before/during/after K, reversible visibility without active Space change, and two committed Space changes. Exclude setup transitions, manual movement and focus loss.
5. On corrected builds, `python lab.py bootloader` enters UF2 mode and `python lab.py restart` requests an ordinary reboot. After a combined restart, check the Mac HID listing before opening the serial port, then verify the encrypted subscriptions and repeat the focused test. No pairing or start command should be necessary.

## Provenance

GPL-3.0-only. The C maps, feature and contact encoding adapt [ELAN-Magic-Trackpad](https://github.com/coelacant1/ELAN-Magic-Trackpad/tree/1852a569828aa1f690b21d7665c845a558c07474) and the sibling Rust lab, including its keyboard descriptor and test trajectories. Probe and analyzer adapted from the sibling lab. ZMK and Zephyr retain upstream notices and licenses. The lab identity and emulated accessory data are for personal compatibility testing.

## Recorded verification

The exact flashed UF2s are under images. Run `shasum -a 256 -c images/SHA256SUMS` before use. The [automated evidence check](tests/evidence.py) reads only saved files. Run `python tests/evidence.py` to reproduce the event measurements without a board. See [the handoff](HANDOFF.md) for the limits of the experiment and the first pairing failure.
