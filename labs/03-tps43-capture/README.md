# TPS43 capture lab

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

[Experiment 3 hardware results](HANDOFF.md) · Interactive trace · [Fast results and ordering advice](FAST.md) · Current image

Standalone Zephyr application for this right nRF52840. No ZMK application, matrix, HID, radio, settings or flash writer is linked. Only the board definition and pinned Zephyr environment come from the ZMK workspace. The Mac client validates the USB product, VID/PID, interface classes, serial port and firmware handshake. It only reads and writes this lab's serial protocol. The firmware never starts a capture on boot.

## See the physical trackpad live

The right controller now runs capture v6. Open **build/TPS43 Live.app** in this checkout. To rebuild the viewer, close it first and run the following from this lab on macOS after setup.

```sh
./viewer/build.sh
open "build/TPS43 Live.app"
```

The local WebKit window uses [live.py](live.py) through an anonymous pipe. No server, Internet connection, browser permission or host input is involved. The app stays in the lab's build directory because it loads the HTML, Python virtual environment and serial reader from the checkout. Closing the window quits the reader and frees the port. **Close the viewer before using capture.py**, including for software bootloader entry.

Touch the pad to see the active slots. Each dot has a one-based slot number and a separate contact ID in the sidebar. Color follows the slot. Raw coordinates stay unchanged when rotating or mirroring the display. Outer ring size follows area, the bar shows relative strength, and trails fade after 450 ms. Space toggles Freeze while acquisition continues. Reset view restores the default 180° display rotation and clears counters without resetting hardware. Lost connections clear the contact display and the reader retries automatically.

The instantaneous sensor cycle comes from register 000C. The readout and chart use differences between valid MCU read-completion timestamps, with one second of data for Hz and two seconds for the plot and p95. USB gaps count skipped live sequence numbers. UI skipped counts messages discarded when the web view falls behind. Idle reads can far outpace actual sensing. These numbers cannot measure touch-to-display latency. No live trace is saved.

The viewer checks the v6 identity, probes the sensor and reapplies volatile streaming and default-address settings if needed. The viewer uses the [binary fast protocol](FAST.md). The older live command remains available and returns P then CRC-protected L rows with sequence, elapsed microseconds modulo 2^32, previous cycle ms, mode, retry flag, error and the same events as batch capture. The reader sends a heartbeat every 350 ms. DTR loss, a stop byte, or 1.5 s without heartbeats ends live mode under normal USB operation. No bootloader command is exposed in the UI. The standalone check mode in the app executable uses a real idle connection and a separate two-dot drawing fixture from viewer/check.js.

Choose **Tune** to compare a 100 kHz baseline with Fast at 390 kHz. Presets populate the controls. Apply commits them to volatile sensor registers and rechecks the readback. Save current writes only the active numeric profile to the ignored .local/preferred-profile.json and loads it at next launch. The viewer defaults to split 6. The first fast trial used 5. Touch threshold sets the global multiplier and the release multiplier four counts lower. The I²C speed applies only during fast streaming. See **Axes** to measure horizontal and vertical merging. Current timing and trial aggregates update in build/fast-stats.json. No finger paths are saved.

## Local use

Run from this directory on Apple Silicon with Xcode command line tools, Git, uv, CMake and Ninja. The environment and SDK are already installed here. For a fresh checkout run `./setup.sh` first. This uses ZMK 603bc3c75759ae59ead26d7e772f91157833a2e8, Zephyr 10ba6d0cb38bc3d258775d27982f707599320085, the commits in [modules.lock](modules.lock) and SHA-256 checked Zephyr SDK 0.17.4. It needs no other Corne checkout.

```sh
./build.sh
./test.sh
shasum -a 256 -c images/SHA256SUMS
shasum -a 256 -c results/SHA256SUMS
source env.sh
python evidence.py
python analyze.py results/hardware/triangle-3.wire
python replay.py
```

Build and test never flash. The test script verifies the ELF and UF2, runs the portable C tracker under ASan and UBSan, executes the linked Cortex-M4 command function against mocked peripherals, tests damaged inputs and checks physical evidence offline. The saved capture v3 corresponds to commit affa127. v4 adds a longer configuration read and explicit default-address commands. The v4 ELF uses 42,144 B flash and 247,440 B RAM. The 228,000 B raw sample array is specific to disconnected 12 s batches.

### Right controller only

```sh
source env.sh
python capture.py status
python capture.py probe
```

The final probe reported 6C 06 and default address 0000 after a warm restart. No setup action is needed while those values persist. The board used its existing power routing. The optional `vcc` command drives P0.13 high for a confirmed v2 power switch only. It has not been used here. Never assume the rail polarity on another revision.

After a cold start or sensor reset, probe again. If stale manual setup such as B8 04 remains, use `python capture.py sensor-reset` with the pad untouched to reload sensor defaults. For this module the stored configuration is 6C 07 with pointer 000D. Send `python capture.py stream` to clear event mode, then `python capture.py pointer-zero` and verify 6C 06 and 0000. These changes are volatile. `pointer-default` returns this sensor to 000D. The client prints the readback. Stop on a different identity or unexpected settings. No generic register writer or bus scanner is exposed.

```sh
python capture.py run10 -o results/hardware/new-hold.wire
./trials.sh new-triangle 8 3
```

Choose a new name each time. The active window starts about 100 ms after the probe response. Each run lasts 12 seconds followed by a transfer gap. Use run8, run10 or run16 for the nominal start-to-start period in milliseconds. Allow a short gap between commands. The USB port must stay open until END. Interrupted downloads remain as .partial files. Each window starts a new ID sequence. A down at the first sample can be an already-held finger.

1. Start hands off. Record a still center hold for four seconds and an edge rectangle. Repeat with slow horizontal and vertical strokes for orientation.
2. Place A then B about one second apart. Lift A while moving B. Repeat in the opposite order.
3. Place A near top middle and B and C near opposite lower corners, at least 12 mm apart. Lift A and wiggle B and C independently. Try adding a fourth in a square. Review the raw slot indices, strength, area, phase and transitions. A transient fifth contact is only covered synthetically.
4. Save an idle recording under the same configuration. Check retries, alignment, mode, cycle time, RR_MISSED and skipped deadlines independently.

### Software reset and recovery

`python capture.py restart` requests a warm application restart. **`python capture.py bootloader` enters NICENANO** using GPREGRET 0x57 and a warm reset. This worked on the right controller during v1→v2, v2→v3, v3→v4, v4→v5 and v5→v6 transfers. v4 uses the same path and was tested for ordinary restart on hardware. If USB or the application stops responding, the physical double reset is still required. The user reports that the reset switch is intermittent.

The original right device presented as Corne TPS43 at 02100000, USB 1D50/615E. The right bootloader reported nRF52840-nicenano, UF2 0.6.0, S140 6.1.1, 239A/00B3. Confirm physical side and INFO_UF2.TXT before any install. Both halves may have identical bootloader names. [verify.py](verify.py) checks the built image's bounds, vectors, binary, ELF sections, config, USB descriptor and each UF2 block. [Image hashes](images/SHA256SUMS) identify the exact transferred files. Only use the verified right app image on the matched device. Do not erase, update the bootloader or write the full export.

The original app's flash-area table puts MBR/S140 below 0x26000, application at 0x26000–0xebfff, storage at 0xec000–0xf3fff and boot at 0xf4000–0xfffff. Capture restricts the linker to 0x26000–0x45fff. v6 payload ends at 0x30bff, last page end 0x30fff. Finder reported −36 as the volume disappeared on each transfer. The changed USB descriptor, firmware version handshake and successful recordings confirmed installation. Readbacks also verified v1 and v3 payloads and untouched exported regions outside their pages.

Two identical private reads of the original CURRENT.UF2 are kept only in the ignored private folder. The bootloader export covers 0x1000–0xacfff and **does not contain the settings partition**. Existing settings are protected by avoiding writes, with no independent readback of the settings themselves. [recovery.py](recovery.py) verifies these copies, vectors and partition table, and extracts the application only to `private/right-application.uf2` (0x26000–0x6dfff). See recovery checks. This candidate is byte-checked but has never been restore-tested. It would restore the old application's input behavior. Keep private files out of shared reports and commits.

## Data contract

[main.c](firmware/src/main.c) uses TWIM0 at 100 kHz. The RTC clock runs at 32,768 Hz (about 30.5 µs resolution). Timestamps are elapsed microseconds relative to batch start, with unsigned wrap-safe conversion. Start, end of burst and end of communication are distinct. I²C can stretch the clock. A failed read is recorded and retried once after 220 µs. Startup reads have a maximum of four attempts. Each successful burst is closed by EE EE 00. Five consecutive failed polls or an unexpected sensor reset end the batch. Batch mode skips missed deadlines and sends data only after sampling. No extra 10 ms delay follows each read.

[track.h](firmware/src/track.h) defines the portable frame. Scan all five big-endian seven-byte slots from register 0016. Nonzero strength indicates presence. A valid transition from absent creates a new ID. MOVE means changed XY, HOLD preserves strength and area updates, LIFT includes the previous measurement. The frame time is read completion. Invalid reports produce no contact transitions. A reset invalidates continuity. The next valid frame after an error is marked with a gap, including recovered read retries. A lift/re-touch entirely inside a gap cannot be inferred. A downstream consumer needs a stale-contact policy.

Each ASCII line ends in a space, eight hexadecimal CRC32 digits over the preceding bytes, and LF. The lossless wire file has one P header, one S line per bus read attempt, then END with count and reason. A probe-only file contains P. The P fields are result, period in µs, explicit VCC flag, probe retry count, reset acknowledgement, ID bytes from 0000, rate/config bytes from 057A, XY bytes from 0669 and pre-ack status from 000F. S fields are sequence, deadline, attempt (0 or 1), start, read, end, read result, close result, raw hex or dash, validity code, gap and zero or more slot,id,phase,x,y,strength,area groups. Decode enums with [analyze.py](analyze.py). It checks CRC, sequence, times, retry grouping, count, identity and raw contact agreement. It exports a full JSONL and a summary JSON. JSONL is reproducible and ignored in Git.

The preliminary idle10 trace uses 45 bytes from 000C and has 19 suspect readings. Exclude it from conclusions. v3 through v6 use 57 bytes from 0000 and verify all seven ID bytes. Byte 000C reports previous cycle time. 000F/0010 hold mode and status. RR_MISSED is bit 3 of 0010. SNAP_TOGGLE is unrelated to scan sequence. The summaries count adjacent equal 45-byte report bodies, apparent position/phase changes, losses in host transport and skipped deadlines separately. Sensor duplicate and drop counts remain null. Mode-based Hz is 1000 divided by mean reported cycle length, subject to quantization, repeated reads and mode boundaries.

## Sources and provenance

- [Azoteq IQS5xx-B000 v2.1](https://www.azoteq.com/images/stories/pdf/iqs5xx-b000_trackpad_datasheet.pdf), §§4–5, 7–8 and 10.2.9. SHOW_RESET and ACK_RESET are bit 7 at 000F and 0431. Setup complete is bit 6 of 058E. Software reset is bit 1 of 0432. NRST is active low. Polling is supported, RDY is preferred. A low-power initial NACK requires at least 150 µs after STOP before retry.
- [Azoteq module datasheet](https://www.azoteq.com/images/stories/pdf/proxsense_i2c_trackpad_datasheet.pdf), tables 1.3, 2.1 and §5. TPS43 connector pins 1–6 carry RDY, NRST, GND, VDDHI, SCL and SDA. The supply specification is 1.65–3.6 V, typically 3.3 V. The [Holykeebs guide](https://docs.holykeebs.com/guides/touchpad-module/) describes a four-joint adapter. Neither proves the actual reset route here.
- [Linux IQS5xx driver](https://github.com/torvalds/linux/blob/master/drivers/input/touchscreen/iqs5xx.c) corroborates slot presence via nonzero strength, big-endian fields and the close byte. [Adafruit nRF52 bootloader 0.6.0](https://github.com/adafruit/Adafruit_nRF52_Bootloader/tree/0.6.0/src) documents the GPREGRET dispatch and UF2 handling. The board-specific power reference is [ZMK's v2 overlay](https://github.com/zmkfirmware/zmk/blob/603bc3c75759ae59ead26d7e772f91157833a2e8/app/boards/nicekeyboards/nice_nano/nice_nano_nrf52840_zmk_2_0_0.overlay).
- GPL-3.0-only. Setup scripts and dependency pins adapted from sibling Experiment 2, commit 52760a8. Dependencies retain their own licenses. USB 1209/0004 is a local development identifier, with no ownership claimed.
