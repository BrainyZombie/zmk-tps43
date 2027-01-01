#include "track.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct limits lim = {
    .x = 1024, .y = 1024, .max_fingers = 5, .identity = {0, 58, 0, 15, 2, 1, 165}};
static struct tracker tr;
static struct frame f;
static uint8_t raw[REPORT_BYTES];
static void load(unsigned mask) {
    memset(raw, 0, sizeof raw);
    memcpy(raw, lim.identity, 7);
    raw[12] = 13;
    for (unsigned i = 0; i < SLOTS; ++i) {
        uint8_t *p = &raw[22 + 7 * i];
        if (mask & (1u << i)) {
            raw[17]++;
            p[1] = i;
            p[2] = 2;
            p[3] = 10;
            p[4] = 1;
            p[5] = 5;
            p[6] = 4;
        } else
            memset(p, 255, 4);
    }
}
static void step(enum validity e) {
    track(&tr, &f, lim, 123456789012ull, 0, 0, raw);
    assert(f.time_us == 123456789012ull && f.error == e);
    if (e)
        assert(f.n == 0);
}
int main(void) {
    for (unsigned a = 0; a < 32; ++a)
        for (unsigned b = 0; b < 32; ++b) {
            tr = (struct tracker){0};
            load(a);
            step(OK);
            struct tracker prev = tr;
            load(b);
            step(OK);
            unsigned n = 0;
            for (unsigned i = 0; i < 5; ++i) {
                int before = (a >> i) & 1, after = (b >> i) & 1;
                assert(!!tr.active[i].id == after);
                if (!before && !after)
                    continue;
                struct point p = f.events[n++];
                assert(p.slot == i && p.strength == 261 && p.area == 4 && p.x == i && p.y == 522);
                assert(p.phase == (before ? (after ? HOLD : LIFT) : DOWN));
                assert(before ? p.id == prev.active[i].id : p.id > prev.next_id);
            }
            assert(f.n == n);
        }
    tr = (struct tracker){0};
    load(5);
    step(OK);
    raw[17] = 1;
    step(COUNT);
    load(1);
    raw[22] = 5;
    step(RANGE);
    load(1);
    raw[16] = 2;
    step(PALM);
    raw[16] = 4;
    step(EXCESS);
    raw[16] = 0;
    raw[15] = 8;
    step(TUNING);
    raw[15] = 6;
    step(MODE);
    raw[0] = 1;
    step(ALIGNMENT);
    load(4);
    raw[37] = 55;
    step(OK);
    assert(f.gap && f.events[1].id == 2 && f.events[1].phase == MOVE);
    raw[15] = 128;
    step(RESET_SEEN);
    load(4);
    step(OK);
    assert(f.gap && f.events[0].phase == DOWN && f.events[0].id == 3);
    puts("All 1024 slot transitions, error suppression, movement and reset identity passed");
}
