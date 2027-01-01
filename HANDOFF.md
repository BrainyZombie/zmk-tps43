# Streamlined Corne 6B · 1 January 2027

**Offline candidates only.** The last recorded installation is the tagged
6BR and 6BL pair at `corne-6b-verified` (86fa1a4). No hardware was queried,
reset, paired or flashed during cleanup. Keep both on USB power. The previous
left authorization was specific to that 6B installation. Do not assume
permission for another operation. Never use the spare or install stock builds.

See [build, controls and recovery](README.md), the [tagged hardware trials](results/6b/README.md)
and [last recorded status](results/6b/end.txt). The earlier notebook and
retired experiments remain available with `git show corne-6b-verified:HANDOFF.md`
and the corresponding paths at that tag.

## Changes and offline verification

Both halves keep the same matrix, stock keymap, radio parameters, identities,
persistent settings and independent USB recovery. The right remains central
with ZMK keyboard and consumer endpoints on USB and BLE. Native Apple touch
uses the existing encrypted host profile, tuning, centered 43 × 40 mm mapping
and explicit arm after boot. Saved peers reconnect without reopening pairing.

- Removed both BLE history rings and their callbacks, per-key edge counts,
  delivery histograms, redundant sensor metadata and always-true worker
  callbacks. Recovery sleeps now use the requested delay directly. Transient
  HOG retries share one helper. Split security tracking still gates enrollment.
- Kept live readiness, scan age, current contacts, faults and delivery errors.
  The `metrics`, `link` and `half` queries are retired. Developer-only
  [Mac probes](probe/README.md) use the remaining fields and focused events.
- Clean CDC versions append `-clean` to distinguish them from the installed
  pair. Use `control.py --baseline` for tagged versions. Only the tagged pair
  and same-role clean firmware are supported install predecessors here.
  Existing images, private pins, local logs and backups stay outside Git.

Linker usage in bytes, compared with the [verified baseline](results/6b/README.md#install-and-recovery-record).

| Role | Tagged flash | Clean flash | Saved | Tagged RAM | Clean RAM | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Right | 245196 | 243048 | 2148 | 99120 | 97848 | 1272 |
| Left | 189232 | 188092 | 1140 | 67272 | 66088 | 1184 |

Two fresh serial builds reproduced each clean UF2 byte for byte. Final
rebuilds matched. The resolved `.config` and `zephyr.dts` for each role
matched the saved tagged build exactly. The upstream KSCAN deprecation
warning remains. UF2 SHA-256 values and inclusive payload ends follow.

| CDC version | Last byte | SHA-256 |
| --- | --- | --- |
| `TPS43/6BR-clean` | `0x615ff` | `9a90aeb23ef33c7dc3628463082ebbd1f79302dab4500468e90936cd091a91d2` |
| `TPS43/6BL-clean` | `0x53eff` | `d9d3465348f55702897e190038272a3bda8466cc5b919b0247e3ee232855c96a` |

`./test.sh` passed on both roles. Checks cover ELF, binary, UF2, vectors,
partition table, USB IDs/classes, one ZMK USB initializer, linked recovery
thread dispatch, 21 positions per half and rejected stale or wrong CDC
versions. Both linked handlers passed in Cortex-M emulation, including short
ACK rejection, right armed and disarmed, and left without touch. Right tests
also covered cross-half chords, USB/BLE consumer release, retry exhaustion,
21 disconnect releases under pressure, split isolation, native reports,
coalescing, stale cancellation, sensor stalls, identity guards and recovery.
Host sanitizer and analysis tests passed. The optional Mac binaries compiled
without launching them. No physical behavior is established by these tests.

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

At the next separately authorized installs, one board at a time, test and
record **both** software paths on **each** confirmed target. Verify pinned
return after warm restart and direct UF2 reinstall. Check automatic encrypted
reconnection of both bonds, boot with touch disarmed, fresh-scan arming,
held-contact suppression, native gestures, split releases, cross-half typing
and USB/BLE routing. Do not use Lower+Ctrl, which clears the host bond.

On tagged 6B, the Mac and split recovered both bonds. Both halves typed
during scrolling. Consumer reports were tested offline only. Full switch
coverage, active touch during a split loss and long-term reliability remain
open. A split timeout during setup took 8.775 s to restore security. Disarmed
faults also reached 428 with two cancellations. The cause and any connection
between these observations are unknown. The right battery contact is
unreliable. Avoid battery trials, pressure or clamping.
