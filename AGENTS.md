# Right controller experimental firmware

Every experimental build, including reduced probes, must include a dedicated USB CDC
thread for normal warm restart and direct UF2 entry, independent of BLE, sensor,
keymap, viewer and input. ZMK initializes USB exactly once. Verify both commands
in the linked image and check application bounds before installing. Test both on
the confirmed right at the next authorized resets and record the results. Carry
this requirement into each experiment brief and handoff. Use software for normal
updates. The switch is unreliable. Never touch the left or spare. Stock comparison
builds are compile-only and never for installation.
