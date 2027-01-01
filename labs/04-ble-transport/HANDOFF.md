# Experiment 4 · real TPS43 over BLE

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

**Current hardware** runs right-4b4.uf2. See [Idle tuning](README.md#idle-tuning) and the [adaptive delivery audit](ADAPTIVE.md). The user's saved schedule is Idle 50 ms for 60 seconds, LP1 150 ms for 240 seconds, then LP2 250 ms. This supersedes the original 4B4 trial profile below.

**4B6 is the latest offline candidate.** [Sensor supervision](firmware/src/supervisor.c) now owns contact lifetime, stale cancellation, automatic reconfiguration and retry. Offline checks used a linked ARM image with simulated peripherals and clock, including a manually driven timeout handler. No new hardware or native input tests ran. The separate CANCEL transition must release any host state without generating a click. The next USB/BLE keyboard integration must also cancel on output changes, disconnects and unrecoverable queue loss.

4B5 is also an offline build. [Configuration and code flow](CONFIGURATION.md) covers the compiled defaults, named Mac preferences, independent release threshold and validation. Keep both USB software recovery commands in every experiment. Both linked handlers passed in simulation. At the next authorized install reverify the right hardware, then test and record both commands on the actual board. No firmware was installed as part of the refactor.

On 1 January 2027 readback verified a custom 25/65/210 ms schedule with 35/180 second timers and the original 4B4 defaults. The measured deep idle gaps averaged 209.99 and 250.00 ms. Timer settings were read back, without timing a full custom transition. [Live BLE](results/idle-tuning/live.json) resumed with MTU 247 and 15 ms link interval.

Every image and probe must retain independent USB CDC restart and direct UF2 entry without sensor, viewer, BLE, matrix or input. Use the [recovery checklist](README.md#build-and-recovery) and verify each linked build before installing. The right 4B4 passed linked tests, software warm restart and direct UF2 entry and reinstall. The pinned right controller remained at 02100000 with UF2 0.6.0, nRF52840-nicenano and S140 6.1.1 checked both times. Both copies reported Finder −36 at volume disappearance followed by matched TPS43/4B4 replies. Payload 26000–511FF hex. No settings, bootloader or SoftDevice writes. Left and spare untouched.

## Original 4B1 reference

**Passed on the right Corne, 1 January 2027.** The Mac displayed real contacts over a custom encrypted GATT service in TPS43 Live. The right link negotiated **15 ms, ATT MTU 247**. This is an independent right-side measurement. The original test image was right-4b1.uf2. The left and spare were untouched. No HID, keyboard, OS input, split or PCB changes.

**Keep All frames for this diagnostic link.** Latest replaced no motion in its trial. The 12 ms coalescing rule reduced notification volume but increased queue time and relative arrival delay. The trials included different hand movements and idle periods.

| Split 8 comparison | Matched | BLE − USB median / p95 | Queue p95 | Arrival SD | Replaced | Partial lifts USB / BLE |
|---|---:|---:|---:|---:|---:|---:|
| [All frames](results/hardware/compare-all.json) | 4,261 | 9.89 / 17.83 ms | 0.43 ms | 7.70 ms | 0 | 3 / 3 |
| [Latest motion](results/hardware/compare-latest.json) | 5,430 | 9.80 / 17.63 ms | 0.43 ms | 7.67 ms | 0 | 7 / 7 |
| [Coalesced](results/hardware/compare-coalesced.json) | 3,860 | 13.21 / 23.58 ms | 8.30 ms | 6.53 ms | 1,921 | 4 / 4 |

Across these three trials, all 13,551 received BLE packets matched USB by run, sequence and MCU timestamp. Both streams counted 18 downs and 18 lifts including 14 partial lifts. No observed serial gaps, rejected submissions, queue overflow, palms or bus faults. Coalesced had two sensor tuning/status invalidations. Peak reported application depth was one. USB starts before subscription and may continue beyond the last notification. Replacements include idle records. A missing tail is undetectable. Neither side independently verifies physical finger identity.

| Active slots | [USB, radio off](results/hardware/usb-all.json) | [BLE data only](results/hardware/ble-all.json) | [Compare, all frames](results/hardware/compare-all.json) |
|---|---:|---:|---:|
| 1 | 116.51 | 113.74 | 118.12 |
| 2 | — | 88.07 | 93.64 |
| 3 | — | 81.74 | 80.20 |
| 4 | — | 73.56 | — |

Values are valid MCU reads/s on adjacent samples, by reported slot count, with [390, 6, 8, 9, 13, 9, 15], 1024 × 1024 and 180° display. The radio-off motion run captured one slot only. These data do not isolate a small radio effect. Sensor targets were frequently missed, including all 488 qualifying one-slot intervals in Compare. All 360 [initial idle reads](results/hardware/usb-initial.json) recovered on retry. The [split 10 BLE](results/hardware/ble-split10.json) and [split 10 comparison](results/hardware/compare-split10.json) runs are separate.

A live two-second BLE-only window showed 119.4 arrivals/s and 119.8 valid reads/s with one slot. A coalesced window showed 79.7 arrivals/s. These spot readings are distinct from aggregate sensor rates. All-frames Compare had a 13.53 ms median Mac arrival interval and a 47.33 ms maximum. Read to enqueue, enqueue to submit, and submit to local callback medians were 0.245, 0.274 and 0.305 ms. The pinned Zephyr host invokes the notification callback on ATT buffer release. It is not a Mac acknowledgement. Host lag is relative to USB, including receiver scheduling. Absolute latency, unique scans, HID and touch-to-screen timing remain unknown.

Repeated live stops and starts reconnected and synchronized all-up. macOS requested connection approval again. There is no stored bond. Unexpected disconnection during held contacts and queue overflow were tested in the linked ARM simulation. Test forced link loss on hardware before relying on held-contact recovery.

## Recovery and reproduction

Every experimental image, including temporary probes, must retain both USB CDC recovery commands independently of BLE, sensor, viewer, matrix and input. The physical switch is unreliable. Stop the viewer stream and use the [verified client and checklist](README.md#build-and-recovery). Run verify.py and tests/arm.py on every linked candidate before installation. Repeat and record hardware checks on the confirmed right only. Use software recovery routinely.

4B1 passed warm restart and direct UF2 entry on hardware. Verified GPREGRET index 0 values 00 and 57, CRC replies, 250 ms and warm reboot in emulation. Both Finder copies reported −36 at volume loss and the pinned device then answered TPS43/4B1. See installation notes. Payload 0x26000–0x50CFF, page end 0x50FFF. No flash writer or settings backend. Bootloader, S140, original settings and bonds excluded by bounds, without independent readback.

Run ./test.sh offline, then source env.sh and run python evidence.py to check the [saved aggregates](results/measurements.txt). No paths or private exports are retained. The viewer now also saves rate and per-count distributions on subsequent launches. Preserve this lab as the transport reference. A future host-input trial needs its own scope, recovery tests and deliberate authorization.
