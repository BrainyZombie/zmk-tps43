# Corne TPS43 · macOS candidate 1 · 1 January 2027

**Offline only.** No hardware was queried, reset, paired or flashed.
The last recorded installation remains the tagged 6BR and 6BL pair at
`corne-6b-verified` (86fa1a4). The mac1 images build from the streamlined
source (513f074). See [operation and controls](README.md), the
[tagged hardware trials](results/6b/README.md) and the earlier handoffs via
`git show 513f074:HANDOFF.md` or `git show corne-6b-verified:HANDOFF.md`.
The existing left authorization was specific to 6B. No hardware operation
is authorized here. Never touch the spare or install stock comparisons.

## mac1 changes

- A configured USB keyboard connection takes priority on each new cable
  session. Lower+A and Lower+S select USB and BLE. Preferences stay in RAM
  and the old endpoint setting remains untouched. USB suppresses touch.
  BLE automatically enables the existing gated sender. No typing suppression
  or touch shortcut. A CDC disarm inhibits auto-enable until arm or restart.
- The right exposes locked USB Studio on a second CDC function. Lower+D
  unlocks it on USB only. The recovery thread owns the first CDC function.
  The client identifies the function by the USB interface, checks the
  hardware pin and version and fails closed on ambiguous mappings.
- The keymap preserves stock typing and replaces destructive or unavailable
  Bluetooth bindings. Studio presents the six-column layout while preserving
  index 1 on the split wire. The right enables device PM for Studio. Sleep,
  runtime PM, battery reporting and Studio over BLE remain disabled.
- BLE services, identity, bonds, split enrollment, sensor tuning, contact
  mapping and flash partitions are unchanged by design. Keep the existing
  split introduction and do not repeat it for working peers. Keep Windows
  output and OS shortcuts separate from host selection in future work.

## Offline verification

Serial builds and `./test.sh` passed for both roles. Images are separate from
the tagged and clean candidates. The existing upstream KSCAN warning remains.

| CDC version | Flash bytes | RAM bytes | Last UF2 byte | SHA-256 |
| --- | ---: | ---: | ---: | --- |
| `TPS43/6BR-mac1` | 263916 | 111032 | `0x666ff` | `29b5f8fe91bd63c650264652ef1de260e67d41075651b1abfd0e7279766318df` |
| `TPS43/6BL-mac1` | 187904 | 66080 | `0x53dff` | `40a09552624f558a68616d012632b424fc4acf2c6011f639f56a718046a557f6` |

The verifier checks the linked images, USB descriptors, layout indices and
partition bounds. Cortex-M emulation passed both recovery paths on both
roles, including short ACK rejection and both right arm states. Tests cover
automatic touch, fresh clear scans, endpoint transitions, split releases,
sensor faults, key chords and consumer reports. Framed Studio RPC tests
checked locking, physical layout, three layers, a temporary remap and save
using simulated UART and settings. A stalled reply timed out and both
linked reset commands still worked. Actual USB enumeration, flash persistence
and the Studio application are untested.

## Mandatory recovery for both halves and every future image

Carry this into every experiment brief and handoff, including temporary
probes and reduced builds. Keep a dedicated independent USB CDC thread
for warm restart and direct UF2 without BLE, a working sensor, viewer,
keymap, matrix or host input. ZMK initializes USB exactly once. Use software
routinely. The right switch is unreliable. Sensor reset is separate.

For each confirmed nRF52840-nicenano with UF2 0.6.0 and S140 6.1.1, verify
the complete CRC-protected `RESTART` or `UF2` ACK, 250 ms delay,
GPREGRET[0] 0x00 or 0x57 respectively, then SYS_REBOOT_WARM. Reconfirm
both linked paths before any install, armed and disarmed where applicable,
plus the exact role, private hardware pin, USB location, boot metadata and
application range 0x26000–0x6dfff. Preserve each board's separate experimental
NVS at 0x80000–0x83fff. Never erase settings or bonds or modify MBR, S140
or bootloader. Keep private exports and rollback copies intact. Older
single-bond builds may fail to restore the host after split enrollment.

## Pending hardware checks

At separately authorized installs, one board at a time, test and record
**both** software paths on **each** confirmed target. Recheck the pinned
return, USB interfaces and encrypted bonds. Use a USB data connection on
the right. Expect wired keys and silent touch. Before controlled tests,
explicitly disarm over CDC and verify status. Keep the pad clear. Never
generate automatic input. Verify both CDC functions independently, a
reversible Studio edit across a restart and Studio relock. Release all
keys and contacts before normal switches. Check BLE touch startup with
held fingers, USB priority on replug, typing with gestures, fault cancellation
without clicks, split loss, all switches and actual media bindings. The
existing CANCEL fallback can still disconnect the shared Mac link. Do not
use Lower+Ctrl on earlier firmware.

On tagged 6B, the Mac and split recovered both bonds. Both halves typed
during scrolling. Consumer reports were tested offline only. Full switch
coverage, active touch during a split loss and long-term reliability remain
open. A split timeout during setup took 8.775 s to restore security. Disarmed
faults also reached 428 with two cancellations. The cause and any connection
between these observations are unknown. The right battery contact is
unreliable. Avoid battery trials, pressure or clamping.
