# Experiment 3 · Physical TPS43 on the right Corne

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

**Passed for real contact capture and partial lifts over the existing I²C wiring.** On 1 January 2027 the right nRF52840 captured raw, independent contact records without RDY, a new PCB or soldering. The Mac received USB serial data only. The right board subsequently moved to [capture v6 with a live tuning viewer](FAST.md) and software entry to UF2. The fast run measured 117, 92, 82 and 76 valid reads/s with one through four contacts. Physical trial statistics below refer to v3 and v4. The left, spare and previous labs were left alone.

Replay the three-finger trial · Raw trial · [Measurements](results/measurements.txt) · [Reproduction and recovery](README.md)

**For the next experiment**, see the [Bluetooth brief and mandatory software recovery checklist](BLUETOOTH.md#required-recovery-in-every-experiment). Retain USB warm restart and direct UF2 entry in every experimental image. The preferred settings in that brief supersede the earlier test profiles.

## What the physical trials showed

- The user confirmed the wiring had not changed since the earlier one-finger experiment. TWIM at 100 kHz with internal pull-ups on SDA P0.17 and SCL P0.20 reached 7-bit address 0x74. The module identified as IQS572, product 58, project 15, v2.1, bootloader status A5. No reset, RDY or power GPIO was required. The actual reset connection, PCB manufacturer, rail voltage, bus rise times and battery draw remain unmeasured.
- The old application state persisted through a controller reboot. Config B8 04 selected manual control with setup incomplete. The capture guard refused it. An IQS software reset restored 6C 07, 1024 × 1024, XY config 0C, four allowed touches, 13/50/50/80/160 ms cycle targets and a 100 ms communication timeout. Clearing only event mode gave 6C 06. A capture acknowledged SHOW_RESET once. The 2048 × 1792 figure describes the controller maximum.
- In touch 3, contact 1 covered X 14–1016 and Y 7–1015. During the first 3 seconds of the requested hold, 225 samples covered X 481–485 and Y 610–615. Population standard deviations were 1.33 and 1.44 units. Strength was 2233–2312 and area 3–4. These include finger drift and sensor filtering. Physical axis directions have not been calibrated.
- In touch 6, the same three IDs persisted for 164 frames (3.00 s), then four IDs for 52 frames (0.95 s). At 9.135620 s, slot 0 lifted while slot 3 continued alone with ID 9 for 42 frames. The previous first-N approach would have dropped it.
- In triangle 3, sample 441 at 6.942016 s has ID 9 lifting from slot 0. IDs 12 and 11 stayed in slots 1 and 2 for 15 consecutive frames. Slot 0 then received a new ID, 13. At sample 486 the oldest remaining ID, 11, lifted from slot 2. IDs 13 and 12 both moved on 191 consecutive samples over 2.855 s and lifted together at sample 677. Their X/Y spans were 438/271 and 439/374 units. These are sensor-assigned identities. The recording has no external finger ground truth.
- There is intermittent splitting or merging to investigate. For example, touch 3 showed a second weak contact for 11 samples during the edge sweep. Touch 4 showed rapid slot reuse near an edge. Keep the raw records. A production tracker may need temporal filtering and a timeout for stale contacts. Four simultaneous slot reports do not establish reliable four-finger gestures.

## Timing under polling

The table uses consecutive valid reads in active mode with the same finger count. Intervals use the right MCU clock at read completion. The previous-cycle register is the sensor's own millisecond measurement. RR_MISSED means the requested report interval was missed. It does not count lost packets.

| Recording | Contacts | Active samples | Sensor median | Read median / p95 | Read SD | RR_MISSED |
|---|---:|---:|---:|---:|---:|---:|
| touch 3 | 1 | 868 | 13 ms | 12.54 / 13.52 ms | 0.69 ms | 363 |
| touch 5 | 2 | 95 | 16 ms | 16.17 / 16.27 ms | 0.35 ms | 94 |
| touch 6 | 3 | 210 | 18 ms | 18.43 / 18.80 ms | 0.27 ms | 210 |
| touch 6 | 4 | 54 | 18 ms | 18.59 / 18.71 ms | 0.15 ms | 54 |

Touch 6 completed 765 polls out of 1,200 nominal 10 ms deadlines in 12 s. All 765 produced valid samples. Triangle 3 completed 785 polls out of 1,500 nominal 8 ms deadlines, with 788 bus reads including three retries. Longer transactions skipped deadlines. Faster polling alone did not deliver 125 Hz active sensing. The exact number of duplicate or lost sensor cycles remains unknown without a frame counter or separate timing signal. Sequence, count and CRC checks found no transport gaps in the retained complete traces.

**Idle alignment fix.** With the module's default read address 000D, some reads returned the gesture/status region instead of the requested identity prefix at a communication-window boundary. The original 45-byte experiment could miss this. The guarded recorder reads 0000–0038 and rejects any mismatched seven-byte ID. On v4 the following four 12 s hands-off runs changed only the volatile default address and polling period.

| Default address | Schedule | Scheduled polls serviced | Read attempts | Misaligned | Valid |
|---|---:|---:|---:|---:|---:|
| [000D before](results/hardware/pointer-before.json) | 10 ms | 1200 | 2376 | 24 | 1176 |
| [0000](results/hardware/pointer-zero.json) | 10 ms | 1200 | 2376 | 0 | 1200 |
| [0000](results/hardware/pointer-zero8.json) | 8 ms | 1500 | 2850 | 0 | 1500 |
| [000D restored](results/hardware/pointer-after.json) | 10 ms | 1200 | 2376 | 24 | 1176 |

At 0000 all 1,199 adjacent pairs in the 10 ms run had equal reports. The sensor reported 160 ms in LP2, about 6.25 Hz. Low-power wake retries were frequent, consistent with the documented initial NACK. Zephyr returns generic EIO for multiple causes. There were no valid idle contacts. The A/B/A result supports matching the default address to the burst start. The exact electrical cause was not probed. The physical finger trials used guarded v3 and 000D. The 0000 test on v4 covered idle only.

## What to carry forward

Use the [portable tracker](firmware/src/track.c) with acquisition timestamps, all five slot positions, nonzero strength, explicit releases and validity. Keep IDs scoped to a continuous session. Preserve the identity guard and volatile default address setting. Polling is sufficient for this demonstration. It has a measurable idle cost. Test adaptive idle polling, wake latency, pull-ups and bus timing under combined load before deciding whether RDY would justify a wiring change. Keep the large batch buffer out of the integrated firmware.

The prior left-board experiment at 52760a8 proved an encrypted Mac BLE link with simultaneous synthetic ZMK keyboard and native multitouch. The next step is to feed real contacts to that encoder on the right central and validate actual keys, then the split link. This experiment produced no HID, BLE traffic, keyboard events or gestures. It did not validate a real matrix, split, Windows, battery life or end-to-end latency.

The requested keyboard shortcut should eventually switch both modifier/shortcut mappings and trackpad output between macOS and Windows. Keep OS-specific encoders downstream of the same sensor frames. Consider releasing contacts and keys before switching, remembering mode per profile, and stable identities/bonds per HID topology with reconnect where needed. Windows Precision Touchpad over BLE remains unproven. No switching code is in this lab.

## Evidence boundaries

Local tests include all 1,024 slot-mask transitions with sanitizers and a linked Cortex-M4 run with mocked I²C, time, serial output and reboot. Its 750 attempts include deliberate errors. The hardware assertions replay independently captured bytes in results/hardware. They do not turn simulated data into hardware evidence.
