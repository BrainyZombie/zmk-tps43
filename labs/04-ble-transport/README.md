# Experiment 4 · right TPS43 transport

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

The right runs 4B4. The 4B6 sensor recovery candidate has offline test coverage. See [contact lifecycle and recovery](CONFIGURATION.md#contact-lifecycle-and-recovery). See [Idle tuning](#idle-tuning), the [4B3 adaptive measurements](ADAPTIVE.md) and the [original comparison](HANDOFF.md). This is a diagnostic GATT peripheral and CDC application. There is no HID, key scanner, split link, gesture output or host input injection. The Mac displays contacts in a local WebKit window. No web server runs.

## Run

Keep the confirmed right controller on USB for power, configuration, heartbeat and software recovery in every mode. Close other clients of this serial port. Open **build/TPS43 BLE Live.app** in this checkout. Use Start and Stop to change modes. Lift fingers during setup. USB is selected initially and the board starts without advertising.

- **USB** shows green contacts. For a baseline with the Bluetooth stack never initialized, run this first after boot. Returning from BLE stops advertising and disconnects the link, leaving the stack initialized.
- **BLE** sends contact data only through GATT. **Compare** overlays blue BLE rings on green USB contacts. The middle panel follows USB in Compare. The label B3 · 7 means slot 3, ID 7. Labels and the sidebar number slots starting at one. The legend tracks each stream's last received sequence. The lag graph identifies the latest matched pair. Relative arrival can be negative. Freeze pauses rendering only.
- Bluetooth requires Mac permission and may show a pairing prompt. The service is 43EC0400-44AA-49B8-ACE1-4447EC325BB1, with a single write/notify characteristic ending in 0401 in the first group. The viewer filters advertisements by UUID and a per-run T4 name. It writes a fresh 16-byte token from USB on the encrypted link. This is a trusted-bench protocol. The separate lab address is fixed and LE Secure Connections Just Works has no authenticated MITM protection. No bond is stored. No Bluetooth action can reset the board.
- After subscription or reconnect, lift all fingers. The first notification in each epoch is a valid empty measurement. Held fingers are suppressed until then. A connection needs ATT MTU 179 or larger. Reconnect with Stop and Start if permission or the initial connection failed. Disconnected and stale contact displays clear automatically.
- **Tune** changes only bounded volatile settings. The default is 390 kHz, 6 ms target, split 8, filter 09, touch 13, release 9 and palm 15. The two touch thresholds can be tuned separately. Release must be lower than touch. Apply verifies readback twice and starts a new run. Save current stores the numbers locally. **Axes** estimates spacing during repeated two-to-one merges, using the reference lab's procedure. Neither display rotation (180° initially) nor mirror changes sensor coordinates.
- For each test leave the pad empty initially. Move one, two and three widely spaced fingers for at least five seconds each. Arrange three in a triangle. Lift one as the others move and finally lift all. Keep the same profile across USB, Compare and BLE. Try all four policies with equivalent motion. Adaptive is selected by default.

## Idle tuning

Open **Idle**. Leave Polling on **Follow** to have the controller follow the sensor. Set **Scan every** for the measurement interval and **Stay for** for time in that stage before moving on. The panel shows the actual mode and previous cycle while connected, plus the estimated wait from entering Idle to deep idle. This estimate assumes no activity or proximity wake. The sensor manages its transitions. Idle Touch is a separate state for held contacts and remains unchanged.

| Stage | Default scan | Default stay | Adjustable stay |
|---|---:|---:|---:|
| Idle | 50 ms | 60 s | 1–240 s |
| Low power (LP1) | 150 ms | 240 s | 20–1,200 s in 20 s steps |
| Deep idle (LP2) | 250 ms | Until wake | — |

The current [profile](firmware/tps43.conf) enters LP1 after one minute and reaches deep idle after five minutes from entering Idle. Each interval is independently adjustable from 10 to 250 ms in 5 ms steps. These are targets. Faster stages can consume more power and slower ones may delay wake. For a first trial, try 25 ms in Idle and leave LP1 and LP2 alone. To defer deep idle for about two minutes after entering Idle, set Idle to 20 seconds and LP1 to 100 seconds.

Set values before **Start**, or lift all fingers and use **Apply** during a run. Apply starts a new measurement, verifies sensor readback and reconnects Bluetooth. macOS may ask to connect again. USB mode is convenient for repeated changes. **Save current** remembers the applied touch and idle settings on this Mac. Previously saved seven-number touch profiles load with the default schedule. **Defaults** in Idle stages the default schedule only. **Saved** in Idle stages the saved schedule only. Apply or Start to use the staged values. Restore defaults before downgrading to a previous lab image with stricter sensor checks.

Fixed uses the original controller polling floors with the selected sensor settings. To reproduce the older fixed baseline set Idle, LP1 and LP2 to 50, 80 and 160 ms with durations of 10 and 20 seconds. The sensor uses volatile cycle registers 057E–0583 and timers 0586–0587, with readback before streaming. See [Azoteq IQS5xx-B000 sections 4.1–4.2](https://www.azoteq.com/images/stories/pdf/iqs5xx-b000_trackpad_datasheet.pdf#page=20) and [page 33](https://www.azoteq.com/images/stories/pdf/iqs5xx-b000_trackpad_datasheet.pdf#page=33).

In Adaptive mode, use **Test fallback** to send a single synthetic congestion hint. **Reset counters** clears only the footer retry group for the current view. See [the counter definitions](ADAPTIVE.md).

## Measurements

The idle_schedule field records polling strategy, intervals in milliseconds and durations in seconds. The Python reader updates build/run-*.json every two seconds and at normal stop. Retained results are aggregate only. The viewer does not log coordinates, link addresses, tokens or device serials. Use a new session per trial. Copy its final JSON to results/hardware for a durable measurement. The first viewer recorded whole-run distributions and active rates. Later versions also break down matched timing and delivery by active count. Timing samples use a bounded history of 8,000 intervals per metric. Counters are cumulative.

The 176-byte T4B4 and T4B6 formats are defined in [wire.h](firmware/src/wire.h) and [wire.py](wire.py). Each includes a run ID, 32-bit sample sequence starting at 1, 64-bit read-completion microseconds, cycle, status, validity, five fixed-position slots with full IDs and explicit lifts, source totals, transport diagnostics and CRC32. A missing or suppressed sample cannot establish a lift. IDs follow IQS slot assignment only. The tracker cannot resolve a merge or recover a lift and retouch inside a gap.

All modes share the same explicit-address 57-byte burst and seven-byte identity guard. Configuration at 100 kHz checks 003a000f0201a5, 1024 × 1024, XY 0C, four allowed touches, configuration 6C06/6C07 and pointer 0000/000D. Only guarded volatile setup is allowed. The fixed reference uses a 3.5 ms active floor and 8 ms for idle or rejected reads. Follow adjusts the next start using the last valid mode and previous-cycle measurement. A failed read is retried once after 220 µs. 4B4 and 4B5 stop on reset or five consecutive bus failures. In 4B6 the sensor worker cancels held contacts, reinitializes with backoff and resumes the same session. During initial setup the viewer can still send heartbeats and stop while waiting for the pad. Low-power retries, rejected palms, failed reads/closes and sensor RR_MISSED have independent counters. Valid reads are not unique scans. Active Hz uses read-completion intervals with unchanged active contact count. In coalesced streams the rate uses source deltas across omitted motion. Only adjacent source pairs contribute to read percentiles.

- ZMK events feed independent consumers. The app queue holds 32 records. All frames allows six notifications in flight at the application layer. Latest limits this to one and replaces adjacent unsent motion. Coalesced also spaces isolated motion submissions by at least 12 ms. Down, lift, invalid, gap and sync records break replacement. Overflow or a rejected submission discards the backlog and waits for an empty sample. Source totals survive those events. Epoch changes separate gaps from reconnection. Unsent records purged during an epoch reset and missing tails are not individually countable.
- BLE serial counts submissions in each epoch. Source sequence counts polls. Replacements are intentional. Serial gaps show missing observations after submission and cannot localize a radio fault. UI skips, USB short writes, rejected notifications and CRC failures are separate. Depth includes the submitting record and outstanding callbacks. Enqueue, submission and latest prior callback time use the MCU clock modulo 2³² µs. Completion is a Zephyr callback and may be sampled only once for a group. It does not prove Mac receipt.
- USB is timestamped at the read returning the final bytes. BLE is timestamped at CoreBluetooth callback entry before crossing the pipe. Both use Darwin mach_absolute_time in ns. USB batching, host scheduling and the receiver contribute to the difference. Only identical run, sequence and MCU timestamp match. The chart shows BLE minus USB in ms. The histogram uses 5 ms BLE arrival bins, the last bin includes everything at or above 40 ms. Jitter is population SD. No absolute, HID or touch-to-screen latency is inferred.

## Build and recovery

On Apple Silicon with uv, Git, CMake, Ninja and Xcode tools, run from this directory.

~~~sh
./setup.sh
./test.sh
./viewer/build.sh
source env.sh
python capture.py status
~~~

Setup uses pinned ZMK 603bc3c75759ae59ead26d7e772f91157833a2e8 and Zephyr 10ba6d0cb38bc3d258775d27982f707599320085. The small patch in this lab's isolated checkout builds ZMK's event manager and the diagnostic application in place of the normal keyboard sources. ZMK_BLE is its HID path and is disabled. Native Zephyr BT_PERIPHERAL and LL_SW_SPLIT implement the link. Zephyr initializes CDC at boot. Build and test never open hardware. Tests emulate linked ARM functions with mocked peripherals, exercise tracker masks with sanitizers and run WebKit with a local fixture.

**Every experimental image, including reduced probes, must retain USB CDC restart and direct UF2 entry without a working sensor, radio, matrix, viewer or input.** For the confirmed right nice!nano UF2 0.6.0 only, restart sets volatile GPREGRET[0] to 00 and bootloader sets 57 after a CRC acknowledgement and 250 ms delay. Both call SYS_REBOOT_WARM. The sensor has no role. The serial handler runs separately and always accepts stop and recovery. DTR loss or 2.5 seconds without heartbeats cancels acquisition. The physical switch is unreliable and is a fallback if USB or the app fails.

Before migrating from confirmed capture v6, close the reference viewer and run `python capture.py pin-confirmed-right-v6` in this lab. This stores only a local hash. The v6 client in the wired lab handles its reset. For 4B1 through 4B6, stop streaming before using `python capture.py restart` or `python capture.py bootloader` from this lab. The viewer supports 4B4 through 4B6. The control client verifies the unique USB product, VID/PID, CDC classes, matching serial hash, port and firmware reply. Do not clear or transfer this pin to a different board.

Before any authorized installation, rerun verify.py and tests/arm.py against that build, compare the exact UF2, check the physical side and confirm the sole NICENANO at the matched USB port. Verify INFO_UF2.TXT for nRF52840-nicenano, bootloader 0.6.0 and S140 6.1.1. Only copy the application UF2. Test both recovery commands and record re-enumeration. Never erase, copy the device export or write settings. The lab limits images to 26000–6DFFF, inside the original application. MBR/S140 below 26000, settings EC000–F3FFF and boot F4000–FFFFF are excluded. Original settings and bonds have no independent readback. Do not operate on the left or spare.

GPL-3.0-only. Adapted from tps43-capture-lab 398eb13 and the ZMK build environment from zmk-multitouch-lab. USB 1209/0005 is for local development. Dependencies retain their licenses.
