# Experiment 6B · USB-powered hardware observations

For motion and gestures only the left was seated in a Corne. The right used
the physical TPS43 without a keyboard body. Both were seated later for keys. Both stayed on USB power during
the measurements. No generated keys or gestures. Only the right provided
keyboard HID to the Mac. The split was independently encrypted.

## Matched motion

Ordered trials with two rounds each, middle 8 s of 9 s prompts. Two one-finger
circles and two two-finger vertical scrolls per condition. All 12 interiors
had stable active contact IDs and continuous native callback sequences.
Rates are means across windows, gaps are totals over 32 s per row, and
age is the maximum over the entire arm, sampled at sender selection on
successful local submission. The raw summaries include per-window p95,
p99, maximum, device rate, key counts and pressure counters.

| Condition | One finger/s | Two fingers/s | Groups/s | Gaps >25 ms | Worst gap ms | Max age ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [No split, scan off](host.txt) | 121.36 | 96.46 | 65.79 | 29 | 30.610 | 1.740 |
| [Idle split](idle.txt) | 122.25 | 96.97 | 65.82 | 27 | 30.729 | 1.709 |
| [Typing on left](busy.txt) | 121.80 | 98.22 | 65.98 | 29 | 30.553 | 2.166 |

The largest p95 was 15.582 ms. No local touch replacements, late discards,
submission errors, overflows or age samples over 5 ms. Peak depth one. No
recorded reconnect or parameter change during any arm. The small differences
do not establish an effect on throughput. A 3 ms gap starts a callback group.
These are Mac arrival groups, not radio counts, one-way latency or proof of
lossless RF delivery. Manual paths, fixed order, different idle states and
two repeats limit comparison. See [6A definitions and trials](../6a/README.md).

The busy run saw 514 remote edges across the full arm. Left local and right
remote counts both reached 598 since startup, zero counted drops or retries.
The two interior scrolling windows had 54 and 48 key downs between nonzero
precise non-momentum scroll events, with matching up counts. Both one-finger
windows also had pointer activity and typing. In the first, the final A down
was 42 ms before the cutoff and its up 57 ms after. At prompt changes the
original view stopped recording keys as soon as the instruction changed.
Two further key downs near the ends of the one-finger prompts had no recorded
up before that display gate closed. Do not infer complete key delivery or
loss from that gated trace. Prompt edge deltas exclude the lift breaks.
AppKit has no device attribution. The observer and firmware counters provide
separate evidence of real touch and split activity.

## Key and link checks

[Initial letters and routing retry](keys.txt). Every left letter produced a
matching Mac down and up. An early test ended on focus loss. A subsequent
Shift hold tripped the probe's modifier guard, so the disarmed key-only
prompt now allows Shift. The complete retry showed Shift+A, Lower+Q → 1,
and A S D F G with five balanced pairs on USB then BLE. No media binding
on the upstream keymap. The later two-half trial is below. The linked tests exercise both sets of matrix coordinates.

[First join](join.txt) and [after all three motion runs](post-motion.txt)
show one uninterrupted host session with 15 ms interval, latency 22,
timeout 2 s and effective ATT MTU 247. The split used 7.5 ms, latency 30,
timeout 4 s and MTU 23. Both security levels were 2. Host interval preferences
remained 9–12 units. Split security is event 5, with reason 0 on success.

[Loss of the left](lost-link.txt) was a deliberate CDC warm reboot during A.
AppKit recorded A-up during the split outage. The right recorded reason 8
and reconnected 259 ms after reporting the timeout, with security back at
604 ms. This excludes the preceding supervision timeout. Fresh S down/up
arrived. Host history and touch reset count were unchanged with touch
disarmed. An active gesture during split outage remains untested.
[Restarting the right](bond-return.txt) restored both encrypted links without
opening either pairing gate. [Native driver check](recognition.txt).

## Gestures and reconnection

After the right restart, the Mac and split reconnected without USB
introduction. [Two staggered scroll joins](gestures.txt) each kept the first
contact and yielded 64 and 56 moving scroll events. The next two staggered
joins registered magnification in both directions across the exercise. There
were 61 positive and 83 negative events over the whole trial, plus rotation.
Three contacts were observed, with some changes in contact count. The
[neighboring Space](spaces.txt) appeared without activation then disappeared
three times (0.775, 1.474 and 1.200 s). The fourth reveal ended in a full B
to A switch. The Space notification followed the guard stopping capture.
Exclude setup and subsequent navigation after disarm. No full reverse switch
is attributed to the pad. See [post-test status](post-gestures.txt).

The [held-contact check](hold.txt) disconnected the host by deliberate disarm
while touched. Status changed from disconnected to encrypted and subscribed
in 880 ms. The subsequent 8.014 s check kept one contact with sync=0 and sent
unchanged at 2645. Release restored sync. Fresh touch moved the pointer.
No click recorded. The split history remained unchanged across this host
disconnect. [End of touch trials](final.txt) and [driver](recognition-final.txt).
This is cancellation by disarm. A stalled sensor was tested offline only.

## Install and recovery record

Both UF2s matched their linked ELF and binary, nRF52840 family, vectors,
single USB initializer, flash table, recovery thread and linked reset tests.
A second serial build of both images reproduced both files byte for byte.
No flash readback. No settings erase. Same dedicated per-board experimental
NVS addresses 0x80000–0x83fff. Both boards independently reported
nRF52840-nicenano, UF2 0.6.0, S140 6.1.1 on each boot session. Each transfer
used a software ACK, the sole associated disk at the predecessor USB
location, same-session Finder Quick Look metadata, verifier rerun and only
the role's UF2 in Finder. Finder −36 was observed on right reinstall and
both left transfers. The pinned version and status returned after each.
Stock comparisons were never installed.

| Role | Linked checks | Initial return | Warm restart | Direct UF2 and reinstall |
| --- | --- | --- | --- | --- |
| Right, from 5A5 | [6BR](test-6BR.log) | [installed](right-install.txt) | [passed](right-warm.txt) | [passed](right-return.txt) |
| Left, from Combo | [6BL](test-6BL.log) | [installed](left-install.txt) | [passed](left-warm.txt) | [passed](left-return.txt) |

Right link usage 245196 bytes flash, 99120 RAM. Left 189232 flash, 67272 RAM.
Last application pages end at 0x61fff and 0x54fff respectively. All releases
under pressure in the linked split test are simulated. The left has no touch
arm state. The stock KSCAN deprecation warning remains on the pinned Zephyr.

## Both halves seated later

After the hold trial, the user seated the right in the Corne. During the
disarmed interval the sensor fault count went from 0 to 66 to 428 with two
cancellations. Later status showed fresh valid scans with err=0. The counter
includes palm rejection as well as bus and other errors. No per-fault trace
was running. [Separate split interruption](seated.txt) at uptime 286548 ms
(reason 8, timeout), then a brief connection ending with 62 (failed to
establish), security restored at 295323 ms, 8.775 s after the timeout. The
host remained on session 2. Neither root cause nor any relation between
these observations is established. This happened outside the timed tests.

[Seated keys](both.txt). The first BLE prompt recorded Y U I O P N M.
Left Shift plus right J, left Lower plus right Y (6) and right Raise plus
left Q (Shift+1) all registered and released. Focus loss interrupted the
first switch to USB. The retry verified A J S K on USB and BLE and H J K L
on BLE. Together with the earlier left runs this covers every letter, not
every switch. Consumer volume up and release passed in the linked emulator
on both transports. No physical media key is assigned in the stock map.

[Simultaneous seated test](seated-touch.txt). The Mac recorded 11 A and
9 J down/up pairs during two-contact callbacks. This matches 22 remote and
18 local position changes. 10 A and 6 J downs were also bracketed within
100 ms on both sides by precise nonzero non-momentum scroll events. Both
links stayed up. No new faults, cancels, key errors, touch drops, stale
events or submission failures. Peak pending depth two. Maximum local sample
age 13.092 ms and one above 10 ms, still below the 15 ms floor. This was a
separate free-form exercise, not a fourth matched benchmark. AppKit labels
use key positions on the US layout. The raw local logs stay in ignored build.
