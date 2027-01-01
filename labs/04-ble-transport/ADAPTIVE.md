# Right TPS43 · adaptive transport and polling

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

For the current 4B4 firmware use [Idle tuning](README.md#idle-tuning). This record describes 4B3. Start TPS43 BLE Live in Compare with Adaptive selected. The default touch profile remains 390 kHz, 6 ms, split 8, filter 09, thresholds 13/9 and palm 15. Leave the pad clear at connection. No HID or host input is enabled.

## Test the retry behavior

1. On 4B3 select **Tune → Polling · LP2 → Follow · 250 ms**. In 4B4 choose **Idle → Follow** and set Deep idle to 250 ms. If already running, lift fingers and click Apply. Wait for Low power 2. **Reset counters** in the footer records a new display baseline. It does not change the connection, whole-run file or firmware.
2. Leave the pad idle for a minute. Compare retries per poll, not just the total. Touch and move. Watch the cycle shorten and the read rate rise. Release and watch the mode return through idle and low power. The pad may remain in each mode for several seconds.
3. Repeat with Follow 150, Follow 160 or Fixed. Fixed is the original fast poll loop with LP2 programmed at 160 ms. Use Fixed vs Follow 160 to isolate scheduling. Applying settings restarts the stream and may prompt macOS to reconnect.
4. During movement press **Test fallback**. This sends a simulated receiver pressure hint. Check Delivery · switches for Latest and a return to All frames after a quiet period. Look for replacements and expired motion, then check USB and BLE gaps separately.

| Footer field | Meaning since the local reset |
|---|---|
| Manual retries / polls | First addressed read failed and the controller explicitly attempted one more read. The denominator counts complete polls, including invalid ones. |
| Recovered | The second read returned bytes. Identity, status and close validation are separate. |
| Failed | The retry also failed. A failed close is counted separately in bus faults. |
| Immediate polls | The previous poll took at least its budget, so this poll began with no added sleep. This is common in Active. |

A low-power wake may NACK the first request. Firmware retries once after 220 µs, above the documented 150 µs minimum. A successful forced read can return the same data twice. Neither a retry nor RR_MISSED proves the host missed a new frame. RR_MISSED reports that the sensor itself missed its configured cycle goal. A busy loop cannot recover an unseen scan. See the [Azoteq IQS5xx-B000 datasheet, sections 4.1, 8 and 10](https://www.azoteq.com/images/stories/pdf/iqs5xx-b000_trackpad_datasheet.pdf#page=20).

## Measurements and code audit

The 4B3 idle trials used USB only with radio off. Each run read until the first packet at or beyond five seconds. These counts include the first read. The rate is calculated from consecutive MCU timestamps.

| Schedule | LP2 setting | Measured reads/s | Polls | Manual retries | Failed |
|---|---:|---:|---:|---:|---:|
| Fixed | 160 ms | 123.41 | 618 | 618 | 0 |
| Follow | 160 ms | 6.25 | 33 | 2 | 0 |
| Follow | 150 ms | 6.66 | 35 | 1 | 0 |
| Follow | 250 ms | 4.00 | 21 | 2 | 0 |
| Follow repeat | 250 ms | 4.00 | 21 | 2 | 0 |

The 250 ms setting produced 23 addressed read attempts versus 1,236 in the fixed run. This counts reads and retries only, excluding setup and close commands. It does not measure battery current. Slower idle scans can delay the first contact. The exact touch onset and sensor readiness are unknown without an external reference. The [interim 4B2 trial](results/adaptive/4b2/idle/poll-3.json) accepted a 300 ms LP2 register setting but reported 255 in every one-byte previous-cycle field. 4B3 limits LP2 to 150, 160 or 250, checks the high byte is zero and changes only the low byte with verified readback.

- [Acquisition](firmware/src/cadence.h) budgets time from poll start, subtracting the entire transaction and dispatch cost. Active targets the preceding 5–20 ms measurement minus 0.5 ms of lead. Out-of-range active values fall back to a 3.5 ms floor. Rejected frames or contacts outside active mode use 8 ms. Idle and LP modes follow the reported time within 3 ms of the verified mode target, otherwise use the target. A mode change therefore cannot carry a 250 ms sleep into Active.
- [Delivery](firmware/src/adaptive.h) begins with all frames. It switches on three queued packets, four outstanding callbacks, a queued packet older than the link budget, transient transmit pressure, or a receiver hint. The budget is one link interval clamped to 15–30 ms. Latest under Adaptive limits submissions to one outstanding callback and paces standalone motion by that budget. It discards superseded or over-age pending motion and preserves transitions, invalid reports, sync and gap barriers. Static Latest retains its original behavior. The adaptive state clears at the next eligible sample after two seconds without renewed pressure, with the pending queue empty and at most one callback outstanding.
- [Sender](firmware/src/radio.c) now waits for an event or deadline in place of 1 ms coalescing checks. The queue takes a pointer and copies the packet once into its ring. Transient EAGAIN/ENOMEM errors have three bounded retries with epoch checks. Hard failure or queue exhaustion still requires all-up synchronization. Already submitted notifications cannot be withdrawn. The application cannot see all controller buffering.
- [Mac feedback](monitor.py) triggers on three excursions in 500 ms above the larger of 35 ms or two link intervals, with 350 ms between hints. Compare uses BLE arrival minus USB arrival. BLE-only uses the excess host interval over the corresponding device interval. Hints travel on USB CDC. Host scheduling can cause excursions. This is not an RF interference detector. The firmware's own queue checks run independently of these hints.
- [Recovery and overhead](firmware/src/main.c) keep serial commands in a separate thread. The idle command poll sleeps 8 ms with DTR or 30 ms without DTR, previously 1 and 10 ms. The diagnostic viewer still needs CDC and a heartbeat. A battery-only keyboard would need separate power measurements and a different host feedback path.
- The [viewer](viewer/live.html) uses the pre-render measurements, clears stale contacts, and refreshes on incoming data even if WebKit throttles animation callbacks. A [hardware trial with one synthetic hint](results/adaptive/4b3/fallback.json) recorded 119 matched arrivals including eight in fallback. The two switches returned to All frames in the same epoch. No noisy-room or forced RF outage was tested. The [later snapshot of the same session](results/adaptive/4b3/motion.json) includes real motion. Do not sum the two snapshots.

The 4B3 motion snapshot contains 7,440 valid reads and 14 successful manual retries. There were 6,907 immediate next polls, mostly during Active. All 7,365 received BLE notifications matched a USB sample. Both transports showed 17 downs, 16 lifts and eight partial lifts at the snapshot boundary, with one contact still active. No observed USB or BLE gaps, no automatic pressure signal and no queue overflows. MCU valid read rates were 121.05, 96.72, 82.34 and 72.73 per second for one through four active slots. BLE arrival minus USB was 9.63 ms median and 17.33 ms p95 across the mixed session. The previous cycle, read interval and relative arrival are different measurements. No physical touch-to-screen timing was measured.

## Reproduce and recover

Run ./test.sh for offline checks only. On the confirmed idle right with a matching client and firmware, with the viewer stopped, run source env.sh then python trials.py build/new-idle --seconds 5. Use a new output folder. This USB-only trial changes volatile rates, ending with Follow 250. It never flashes.

**All future images and probes must retain independent USB CDC restart and direct UF2 entry.** Keep both reachable without BLE, sensor, keymap or viewer. Follow [the recovery checklist](README.md#build-and-recovery) before each install. The physical switch is unreliable. Both 4B2 and 4B3 passed linked recovery checks and real restart and UF2 tests. Same right port 02100000 and pinned serial. Confirmed nRF52840-nicenano, UF2 0.6.0 and S140 6.1.1 on every entry. The 4B3 warm restart returned in about 1.44 s. Finder reported −36 on both 4B3 transfers at volume disappearance. Both were followed by the matched TPS43/4B3 reply. The first USB inventory during UF2 re-enumeration raced disconnect. The next inventory confirmed the correct volume. No readback of settings or private exports was made. Bounds for both builds end at 0x510ff, page end 0x51fff. No left or spare operations.
