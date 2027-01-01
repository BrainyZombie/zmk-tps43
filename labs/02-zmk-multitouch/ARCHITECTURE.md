# Corne keyboard and multitouch architecture

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

Design record • 1 January 2027 • Experiment 2 hardware baseline `52760a8`

**Goal.** Type and use native trackpad gestures at the same time over one encrypted Bluetooth pairing with the active computer. A keyboard shortcut should switch macOS and Windows modes without reflashing. The firmware should work without a desktop input translator.

**Evidence.** [Experiment 2](HANDOFF.md) proved the Mac path on a detached left controller with synthetic contacts and a ZMK position event. The right-side sensor, complete split keyboard, Windows output and mode switching are separate validation steps. The [lab README](README.md) describes the firmware that actually ran. The design below describes the intended product.

## Two input paths on the right half

```text
Left matrix ── ZMK split BLE ──┐
Right matrix ──────────────────┴─ ZMK behaviors and keymap ── keyboard reports ──┐
                                                                                 ├─ encrypted BLE ── active host
Right TPS43 ── I²C ── raw samples ── tracked contacts ── selected report encoder ──┘
```

Keep the right half as ZMK split central, as configured in the Corne shield. It acts as a BLE peripheral toward the computer. The left half sends ordinary key positions. Keeping contacts on the right avoids sending full touch frames over the split link. The right controller needs capacity for the inter-half connection as well as the host. The lab's one-connection and one-bond limits were specific to the detached test.

## What changes

| Layer | Proposed work | Reuse |
| --- | --- | --- |
| Board and sensor | Enable the physical TPS43 on the right only. Verify wiring, chip, registers, orientation and update rate. Start with polling if RDY is unavailable. | Existing Corne matrix and right-central configuration |
| Sensor driver | Read each complete sample and preserve all contact slots. Disable duplicate relative mouse output while native touch is active. | Audit the existing I²C routines against captures |
| Contact tracking | Maintain identity through movement, partial lifts and reordered slots. Calibrate coordinates, filtering and palm rejection from real traces. | One shared implementation for all hosts |
| Host encoding | Convert tracked contacts into Apple reports, Windows reports or a generic pointer. Let native drivers recognize gestures where supported. | [Mac maps](firmware/maps.h) and [feature handling](firmware/protocol.c) |
| Keyboard | Add a mode shortcut and OS-specific modifier or shortcut mappings. Retain ordinary typing, holds, combos, layers, encoders and consumer keys. | ZMK matrix, behavior, keymap and HID state machinery |
| HID over GATT | Combine the selected trackpad services with full keyboard output. Route both to the same active encrypted host. | [Lab service table](firmware/hog.c) and Zephyr Bluetooth host and controller |
| Split and power | Size connections, bonds and buffers. Measure input latency, contention, idle behavior, wake and battery cost. | ZMK split transport, settings and power management |

Prefer a reusable ZMK module with separate sensor, tracking, encoder, mode and transport code. Keep the keymap and shield configuration in the Corne project. [The lab patch](zmk.patch) selected a replacement for ZMK's HID-over-GATT implementation in `app/CMakeLists.txt` and gated pairing in `app/src/ble.c`. The serial pairing gate was a lab aid. Reassess the smallest production patch after testing split and profile routing. No changes to Zephyr's radio stack, the bootloader or S140 are planned.

### Boundaries that matter for Experiment 3

Keep two replayable records. A raw sample preserves sensor bytes, slot indices, status, read time and errors. A decoded frame carries a monotonic timestamp, sequence, validity, and contacts with identity, lifecycle, absolute X/Y, strength and area where available. Keep raw measurements alongside any calibrated values. A sensor slot and a tracked finger ID may differ.

- Inspect all available slots. If A and B are touching and A lifts, emit A's lift and keep B's ID and motion. Verify this on hardware.
- Distinguish an I²C failure or duplicated sample from a valid empty frame. Define a bounded recovery policy for lost contacts before enabling host input.
- Measure fresh sample cadence independently of polling rate. Record jitter, coordinate range, noise, simultaneous fingers and partial lifts. Keep the sensor layer independent of Apple and Windows report IDs.
- Use USB CDC capture only for this milestone. Replay the same traces into future encoders before sending live input.

### Moving from the lab to live reports

The Mac test exposed management, multitouch, actuator and keyboard HID services in order. Touch used report ID `0x02` and keyboard used `0x31`. It used a test Apple PnP identity, synthetic battery data and a placeholder actuator. Revisit those choices before distribution.

The lab hard-codes a 150 × 90 mm virtual surface, scripted 8 ms frames and a 38-byte buffer for three contacts. Use measured geometry and timing. Size buffers and check negotiated ATT MTU for the largest supported report, including lifts. The Apple encoder must preserve per-finger state, timestamps and the end-of-touch sequence. Keep synthetic playback as a test fixture.

Replace the lab's K-only guard and unsupported consumer endpoint with complete ZMK keyboard and media reports. Keep sensor acquisition independent of BLE send delays. Under congestion, prioritize key releases and contact lifts, and discard stale queued data on disconnect. Test real modifiers and simultaneous typing across both halves.

## macOS and Windows shortcut

**Required behavior.** Switch keyboard conventions and trackpad output from the keyboard, using a single firmware image. Keep host selection and OS mode as separate settings so the user can change one without necessarily changing the other.

**Proposed controls.** The existing Adjust layer has five Bluetooth profile selectors. For example, Lower + Raise + A could select the Mac profile and Lower + Raise + S the Windows profile. A separate key could override the current profile's OS mode. Remember the selection across restarts. Exact bindings, defaults and whether to offer an independent override remain open.

| Mode | Keyboard example | Trackpad path | Confidence |
| --- | --- | --- | --- |
| macOS | Command for copy/paste and app switching | Apple multitouch | Tested with synthetic contacts |
| Windows | Ctrl for copy/paste, Alt for app switching | Windows Precision Touchpad candidate | Native BLE recognition needs a Windows hardware trial |
| Compatibility | Standard keyboard | Relative pointer, buttons and wheel | Proposed fallback with reduced gesture support |

Use explicit mappings for OS shortcuts so ordinary Control, Alt and GUI keys remain available. Linux and iPad profiles were examples, outside the current requirement.

### Pairing and switching

A [ZMK Bluetooth profile](https://zmk.dev/docs/keymaps/behaviors/bluetooth) selects a saved host. Changing the HID services or the local device identity requires additional firmware work. In the Rust trial macOS cached the old three-service layout after a keyboard was added. Experiment 2 avoided that issue with distinct identities and settings regions for the two test images.

First evaluate a stable local BLE identity and service layout per incompatible protocol, with persistent bonds and an independent split identity. Preserve the inter-half bond through every change. Validate how ZMK's default-identity lookups, advertising and settings handle this before adopting it. Changing key mappings alone should require no reconnect.

1. Consume the shortcut locally. Stop new input, release held keys and contacts to the old host where possible, and drain or discard pending reports.
2. Persist the desired host and mode. If the HID layout changes, disconnect and select the matching identity, report maps and services. A controlled restart is the first implementation option. Measure its effect on split recovery.
3. Reconnect or pair once for the selected identity. Resume after encryption and the required subscriptions are ready. Suppress still-held shortcut keys and old contacts until released.
4. Test repeated switches in both directions, including mid-gesture, offline hosts and power cycles. Check for stale interfaces, stuck keys, leaked input and unexpected re-pairing.

Microsoft's [Precision Touchpad transport guidance](https://learn.microsoft.com/en-us/windows-hardware/design/component-guidelines/touchpad-device-bus-connectivity) leaves native Bluetooth LE behavior to verify on the target machine. Test driver binding, actual gestures and simultaneous keyboard input before promising parity. If the host only accepts ordinary mouse input, expose that limitation explicitly.

## Validation order

1. **Completed.** Rust established the Mac protocol. ZMK and Zephyr reproduced it with synthetic input, including overlap and automatic warm reconnect. See [measurements](results/measurements.txt).
2. **Experiment 3.** Capture real TPS43 data on the right half and establish a repeatable, OS-independent contact stream.
3. **Live Mac input.** Repeat precise scrolling, continuous pinch/spread, reversible and committed Spaces swipes with real fingers. Check pointer control, clicks and key overlap.
4. **Split integration.** Validate the complete keymap and both halves under sustained motion, then measure cold start, wake, reconnect, latency and power.
5. **Windows and switching.** Validate Windows output independently, then test the shortcut, bond persistence and fallback on both hosts.

## Source locations in the shared workspace

- `corne-zmk/config/boards/shields/corne_tps43/` contains the split roles and overlays. Both halves currently declare the sensor.
- `corne-zmk/config/drivers/sensor/tps43_ll.c` and `tps43.c` contain the initial slot parsing and relative mouse path. `corne-zmk/config/corne_tps43.keymap` contains the Adjust bindings.
- [Rust handoff](../01-usb-multitouch/HANDOFF.md) records the Rust comparison and the stale-bond trial. [Lab 2](README.md) holds this design and the tested Mac baseline. [Lab 3](../03-tps43-capture/README.md) holds the independent sensor experiment.
