# Corne TPS43 · macOS candidate 1 · 2 January 2027

**Installed on both confirmed halves.** The right runs `TPS43/6BR-mac1`
and the left runs `TPS43/6BL-mac1` from 04c6771. Use the default client
without `--baseline`. USB keyboard output was selected and touch inactive
at the last check. See [operation and controls](README.md). The previous
[gesture and typing trials](results/6b/README.md) belong to
`corne-6b-verified` (86fa1a4). Obtain fresh board-specific permission for
future hardware work. Never touch the spare or install stock comparisons.

## Installation and recovery record

On 2 January 2027 both roles passed the full offline suite before installation.
Both candidate hashes below and the two tagged rollback hashes matched.
With both halves USB powered, the right was updated and verified first,
then the left. The starting versions were 6BR and 6BL, respectively.
For each of the four transfers, the software UF2 ACK was followed by one
boot volume at the pinned location. Finder Quick Look confirmed
nRF52840-nicenano, UF2 0.6.0 and S140 6.1.1 in the same session.
The installer rechecked the metadata and linked image before each Finder
copy. Finder reported −36 as the volumes disappeared. Each board returned
on its original USB port with the expected hardware pin, CRC and version.
No independent flash readback, settings erase or new pairing was performed.

| Role | Initial install | Software warm restart | Direct UF2 from mac1 and reinstall |
| --- | --- | --- | --- |
| Right | 6BR-mac1 confirmed | ACK, new USB session, uptime 15816 → 3643 ms | 6BR-mac1 confirmed |
| Left | 6BL-mac1 confirmed | ACK, new USB session, uptime 10796 → 2918 ms | 6BL-mac1 confirmed |

Both halves reported split security 2 with zero key drops or failures at
the final check. The Mac link was encrypted and subscribed with MTU 247
and 15 ms interval. The right reported valid scans, no faults, no contacts
and `ble=0 armed=0 sync=0`. A read-only Studio lock-state request on USB
interfaces 3/4 returned locked while the recovery CDC on 0/1 answered the
version command. No Studio edits or generated input. Local evidence stays
in ignored `.work/mac1-install/`.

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
linked reset commands still worked. The live USB checks are recorded above.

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

Before controlled trials, keep both halves on USB power and explicitly
disarm over CDC. Keep the pad clear and never generate automatic input.
Pending checks include a reversible Studio edit across a restart, Studio
relock, held fingers during BLE startup, USB priority on replug, typing
with gestures, cancellation without clicks, split loss, all switches and
physical media keys. Release all keys and contacts before normal switches.
The current CANCEL fallback can still disconnect the shared Mac link.
Avoid Lower+Ctrl on earlier firmware.

On tagged 6B, the Mac and split recovered both bonds. Both halves typed
during scrolling. Consumer reports were tested offline only. Full switch
coverage, active touch during a split loss and long-term reliability remain
open. A split timeout during setup took 8.775 s to restore security. Disarmed
faults also reached 428 with two cancellations. The cause and any connection
between these observations are unknown. The right battery contact is
unreliable. Avoid battery trials, pressure or clamping.
