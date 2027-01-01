# 6A observations

All live observations are from the pinned right, USB continuously connected,
BLE selected. No pairing changes or sensor tuning. The 5A5 warm runs precede
the instrumented installs. The prior USB motion excerpt is reanalysis of the
5A5 combined trial, not a new matched run. It uses the middle 600 ms of every
stable one- or two-finger segment lasting 700 ms or more.

## Reading the traces

- Times marked up are controller uptime in ms. Session numbering restarts
  at boot. Event kinds 1, 2, 3, 4 mean connected, connection parameters
  updated, ATT MTU change and disconnected. Disconnect reason is decimal.
  Interval is in 1.25 ms units, timeout in 10 ms units, latency in events.
- The initial 23-byte ATT setup may precede the connection callback. The
  decoder assigns it to the following connection. On this single UATT bearer
  Zephyr's ATT callback TX limit is the peer receive limit. The effective
  MTU is capped at local 247 and checked independently via bt_gatt_get_mtu.
  The early 6A9 traces were decoded from the same raw events after capture.
- Callback rates are first-to-last rates. A gap of at least 3 ms starts a
  group. A sequence gap refers to the Mac callback sequence. None of these
  measurements identifies RF events, lost radio packets or absolute latency.
- Delivery counters reset on arm, persist on disarm and exclude generated
  tails from age bins. The maximum is sample time to sender selection on
  successful local submissions. Over5/10/15 are cumulative thresholds in ms.
  Peak depth excludes in-flight notifications. Failed counts unsuccessful
  notify calls, including retries. Replaced counts adjacent coalescing.
  Late counts discarded over-budget motion, skipped counts other pressure
  discards. Stale is queue invalidation, distinct from sensor cancellation.
  Status totals (including faults and sent) are since boot.

## Right recovery log

| From → to | Warm restart | Direct UF2 | Installed application |
| --- | --- | --- | --- |
| 5A5 → 6A9 | [first](5a5-warm.txt), [repeat](5a5-warm-repeat.txt) | ACK and matched volume | [6A9](6a9-installed.txt) |
| 6A9 → 6A6 | [passed](6a9-warm.txt) | ACK and matched volume | [6A6](6a6-installed.txt) |
| 6A6 → 6A9 | [passed](6a6-warm.txt) | ACK and matched volume | [6A9 again](6a9-return.txt) |
| 6A9 → 5A5 | same verified image | ACK and matched volume | [original 5A5](5a5-restored.txt) |

Each update began disarmed, with the pinned predecessor, linked ARM restart
and UF2 paths tested armed and disarmed, and application bounds checked.
Each had the sole bootloader at the same USB location and the associated
NICENANO disk. Finder Quick Look showed UF2 0.6.0, nRF52840-nicenano,
S140 6.1.1 on each session. macOS denied direct removable-volume reads.
The installer checked the observed metadata against the current boot
session and reverified the exact candidate before the Finder copy.
Finder reported −36 at disappearance on all four. The same pinned USB
hardware returned the expected version each time and encrypted BLE
reconnected. No independent flash readback. No other board operations.

## Repeated motion

The Mac received real TPS43 callbacks while the focused probe monitored
pointer and scroll activity. Each row covers the middle 8 s of a 9 s prompt
with stable active IDs. The same USB power and sensor settings were used
throughout. Finger paths were manual. Two repeats cannot establish significance.

| Build, round | Fingers | Callbacks/s | Groups/s | p95 ms | p99 ms | Max ms | Gaps >25 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [6A6 1](6A6-interrupted.txt) | 1 | 121.33 | 64.79 | 15.432 | 29.940 | 59.980 | 14 |
| 6A6 1 | 2 | 99.63 | 65.04 | 15.624 | 30.421 | 45.605 | 15 |
| [6A6 2](6A6-motion.txt) | 1 | 123.19 | 65.79 | 15.437 | 16.878 | 30.580 | 8 |
| 6A6 2 | 2 | 98.94 | 65.79 | 15.552 | 17.285 | 30.483 | 7 |
| [6A9 1](6A9-motion.txt) | 1 | 124.08 | 65.42 | 15.387 | 29.723 | 45.133 | 12 |
| 6A9 1 | 2 | 98.75 | 64.91 | 15.648 | 30.026 | 30.744 | 16 |
| 6A9 2 | 1 | 124.45 | 65.67 | 15.386 | 16.965 | 30.526 | 8 |
| 6A9 2 | 2 | 100.00 | 65.54 | 15.610 | 29.860 | 30.886 | 10 |
| [5A5 1](5A5-first.txt) | 1 | 121.53 | 64.78 | 15.462 | 29.996 | 30.627 | 15 |
| 5A5 1 | 2 | 96.75 | 65.54 | 15.625 | 29.969 | 30.600 | 9 |
| 5A5 2 | 1 | 123.57 | 64.29 | 15.434 | 30.051 | 45.027 | 18 |
| [5A5 2 retry](5A5-motion.txt) | 2 | 94.80 | 65.67 | 15.561 | 30.255 | 30.617 | 8 |

Motion order was 6A6, 6A9, then restored 5A5. While starting the second round on 6A6 the pointer
left the grid. The guard disarmed during contact. [Local disconnect and
reconnect](6a6-reconnect.txt) followed. The partial motion was excluded.
One attempt failed focus before arm. Repeated round 2 separately with a
new observer, hence two incomplete files together cover all four windows.
Both 6A9 rounds were continuous in one session. The first began in LP1
(mode 3), and motion restored active polling. No physical onset clock.

On 5A5 the second pair lost one active contact at +610 ms. A different
ID joined at +655 ms. The intervening callbacks disqualify that entire
window despite the CDC snapshots missing the brief change. The fourth
5A5 row uses the separate --last-pair retry. No physical cause inferred.
All 12 included windows have consecutive native Mac callback sequences.
The totals of gaps over 25 ms were 50 (5A5), 46 (6A9), 44 (6A6).
The small differences and overlapping distributions do not justify a
preference change. Each one-finger window included pointer activity and
each pair included non-momentum precise scroll events.
