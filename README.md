# Corne TPS43 · split 6B

The **right** runs the split central, ZMK USB and BLE keyboard and consumer
endpoints, and native Apple multitouch over BLE. The **left** sends keys
over the encrypted split and exposes only recovery CDC over USB. Both use
the upstream six-column Corne matrix and keymap. Keys are live on boot.
Touch starts disarmed and requires an explicit arm after each reboot.

The cleaned pair has passed offline tests only. See the [handoff](HANDOFF.md)
for sizes, recovery requirements and open hardware checks. The [hardware
measurements](results/6b/README.md) belong to tag `corne-6b-verified`.
Use `git show corne-6b-verified:README.md` for the historical workflows.

## Build and test

Use Apple Silicon macOS with Xcode command line tools, uv, Git, CMake and
Ninja. On a fresh clone, `./setup.sh` downloads the [pinned sources](sources.lock),
Python dependencies and checked SDK archives into ignored `.work/`. Once
provisioned, build serially from this directory, offline.

```sh
source env.sh
for image in 6BR 6BL; do
  TPS43_IMAGE=$image ./build.sh && TPS43_IMAGE=$image ./test.sh || exit 1
done
```

The default is 6BR. Output goes to `build/clean/<image>/zephyr/`, separate
from the tagged and rollback files. Always rebuild with `./build.sh`. It
checks dependency revisions, applies `zmk.patch` to the pinned ZMK checkout
and reverses it on exit. Direct Ninja misses the patch. The optional
[stock comparisons](BASELINE.md) lack recovery and must never be installed.

`examples/corne/6b.conf` and `6b.dtsi` hold shared settings. The role
fragments and overlays select the two shields and enable the sensor only
on the right. ZMK assigns keyboard and consumer reports 0x31 and 0x32 to
avoid the touch IDs. The patch also gates pairing, reserves queue space for
releases and retries transient notification errors. The build links no
host probes or test code. The [optional Mac tools](probe/README.md) include
a key viewer, focused trials and offline analysis.

## Operation and troubleshooting

Hardware work requires separate authorization for the particular board.
Keep both on USB power. Use a trusted Mac, the existing private pin for
each side and the exact role. The client checks product, VID/PID, serial
hash, interface classes, one exclusive CDC port, location, CRC and firmware
version. Never enroll an unknown device or substitute the other side's pin.

`TPS43_IMAGE=6BR` and `TPS43_IMAGE=6BL` select the clean versions by default.
For the currently installed tagged pair, add `--baseline` to `control.py`.
For example, `TPS43_IMAGE=6BR python control.py --baseline status` expects
`TPS43/6BR`. Without the flag it expects `TPS43/6BR-clean`.

| `python control.py` command | Effect |
| --- | --- |
| `status` | Right touch and host state, or left split state. Uptime and scan age are milliseconds. |
| `keys` | Split security, queue drops and notification failures including retries. |
| `arm` | Right only. Request BLE and real touch. Wait for `sync=1` after a valid clear scan. |
| `disarm` | Right only. Cancel queued touch. An exposed contact can disconnect the shared host link. |
| `usb` or `ble` | Select keyboard preference on the disarmed right. Release all keys first. |
| `pair` | Request 120 seconds of host pairing on an empty right profile. |
| `restart` or `bootloader` | Independent warm restart or direct UF2 on the selected side. See recovery below. |

- If touch stays silent, check `paired=1`, `sec>=2`, `sub=1`, `mtu>=59`,
  `ble=1`, advancing `valid`, fresh `age` and `err=0`. Lift all fingers
  after arm or reconnect. `interval` uses 1.25 ms units. `faults` includes
  palm rejection. `dropped` includes superseded and late samples.
- A saved peer reconnects automatically. For an authorized first introduction
  of two clean, pinned halves only, clear and disarm, then run `python join.py`
  once. It exchanges static addresses privately via USB for a 120 s split
  window. The host pairing gate stays closed. Just Works cannot authenticate
  an active attacker. Check `split_sec>=2` on both sides and test real keys.
- Only one Mac profile is allocated. Avoid **Lower+Ctrl**, which clears the
  host bond. The other profile slots are unavailable. Keyboard output may
  fall back to USB after BLE loss. Touch always uses BLE. The stock keymap
  has no media binding. Never erase bonds to repeat an experiment.

## Recovery and authorized installation

Every experiment on **both roles**, including temporary probes and reduced
builds, must retain a dedicated USB CDC thread independent of BLE, sensor,
viewer, keymap, matrix and input. ZMK enables USB once. Use software routinely.
The right switch is unreliable and is a fallback only if firmware or USB fails.
On the confirmed nRF52840-nicenano targets with UF2 0.6.0 and S140 6.1.1,
send the CRC-protected `RESTART` or `UF2` ACK, wait 250 ms, write GPREGRET[0]
to 0x00 or 0x57 respectively, then call `sys_reboot(SYS_REBOOT_WARM)`.
The IQS sensor reset is separate.

1. Obtain current board-specific permission. Verify the exact candidate with
   `./test.sh` for each role. Confirm both linked commands, armed and disarmed
   where applicable, USB identity, controller pin, app and partition bounds.
   Keep MBR, SoftDevice, bootloader, settings, bonds and backups intact.
2. Select one role at a time with `export TPS43_IMAGE=6BR` or `6BL`.
   Confirm a clear, disarmed right, release all keys and unlock macOS.
   `python install.py --from-6b` requires the tagged predecessor on that side.
   `python install.py` alone requires the clean version for a reinstall.
   It rechecks the image and both handlers, requests CDC UF2 entry and checks
   the sole associated boot volume at the same location and its metadata.
3. Use `--resume` only for that uninterrupted installer session. A standalone
   bootloader command creates no session. If macOS restricts access, read
   `INFO_UF2.TXT` via Finder Quick Look. Put the exact session marker from
   `.work/boot-session` on line one of `.work/observed-info`, followed by
   the observed metadata. Append `-left` to both filenames for 6BL. Recheck
   with `python install.py --resume` and copy only the verified UF2 via
   Finder if prompted. Never copy exports or erase flash.
4. Confirm pinned return, new CDC version and status on the same port.
   A Finder −36 error on disappearance proves nothing by itself. At the
   next authorized installs, test and record both paths on each confirmed
   board with `python warm_check.py` after 10 seconds of uptime and a direct
   UF2 reinstall. Recheck return and both bonds. Never reset both together.

## Data path

- src/sensor runs a dedicated worker with no host dependency. TWIM0 on P0.17
  and P0.20 starts at 100 kHz. Identity and limits guard volatile configuration
  at 0x74. Each addressed 57-byte read includes a seven-byte identity check.
  All five slots are scanned. Up to four may be active. No RDY line is assumed.
- examples/corne/sensor.conf selects 390 kHz, 6 ms active target, split 8,
  IIR 09, touch/release 13/9, palm 15. Follow mode budgets from poll start.
  Idle at 50 ms lasts 60 s, LP1 at 150 ms lasts 240 s, then LP2 uses 250 ms.
  Targets do not establish achieved rates or unique scans.
- The tracker carries slot identity, monotonically allocated IDs, coordinates,
  pressure proxy, area and explicit phases. Valid absence emits LIFT.
  Palm, excess, reset, outage and 50 ms stale expiry cancel held contacts.
  Five consecutive faults trigger guarded reconfiguration and backoff. The
  one-shot sensor reset for verified legacy mode is independent of USB reset.
  Physical finger identities across merges remain ambiguous.
- src/transport.c separates polling from Bluetooth. The sender runs one
  notification per system work item. In this Zephyr revision ATT allocation
  on that queue uses K_NO_WAIT. Congestion replaces only adjacent unsent
  motion. Transitions and post-gap samples are barriers. Queue loss or stale
  transitions invalidate the output session. A retained connection reference
  and generation isolate reconnects and callbacks. Submitted data cannot be
  recalled. Local completion does not prove delivery to macOS.
- Arming requests the ZMK BLE endpoint. Output requires an encrypted subscribed
  active profile, MTU at least 59 and a new valid empty scan. The encoder maps
  1024 × 1024 through the 180° orientation into a centered contact region.
  The module defaults to the full advertised 150 × 90 mm surface.
  The Corne sample sets CONFIG_TPS43_APPLE_WIDTH_MM=43 and
  CONFIG_TPS43_APPLE_HEIGHT_MM=40 in [6b-right.conf](examples/corne/6b-right.conf).
  These nominal dimensions preserve the host identity and feature record.
  They reduce X and Y travel to 43/150 and 40/90 of the previous range.
  A 21-bit millisecond clock drives one to five
  nine-byte records after an 11-byte header. IDs are allocated independently
  of slot numbers. A new contact starts directly in state 3. Subsequent
  active samples use state 4, and lifts use state 7. The encoder uses
  measured area and strength for per-contact shape and pressure estimates.
  A final lift starts the repeated and cleared lift records
  at +10 ms and idle headers from +20 through roughly 242 ms. A retouch
  interrupts the idle tail. No button bit or keyboard gesture is synthesized.
- Cancellation while exposed tears down the BLE link to avoid completing
  a possible tap. This also interrupts the keyboard on that connection.
  Endpoint loss, disarm and unrecoverable delivery errors use the same
  conservative recovery. Confirm on macOS that cancellation never clicks.
  After reconnect, held fingers remain suppressed until a new empty scan.

## Provenance

GPL-3.0-only. Sensor code, CDC patterns, tests and verification adapt
tps43-ble-lab 6c92d7f407bcff5adafc9aaa2d46a5b41a04a791, derived from
tps43-capture-lab 398eb13. The BLE maps, feature values, GATT behavior,
identity pattern, probe and verifier adapt zmk-multitouch-lab
5617c7754f01d44aebae0642c1b18929a4abf711, its Rust reference and
[ELAN-Magic-Trackpad](https://github.com/coelacant1/ELAN-Magic-Trackpad/tree/1852a569828aa1f690b21d7665c845a558c07474).
ZMK patch context retains upstream MIT terms. Zephyr and modules retain
their own licenses. See sources.lock for exact upstream revisions. USB
1209/0006 and Apple-compatible BLE identification are personal test values.
Management battery data is synthetic and actuator writes have no effect.
