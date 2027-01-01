// SPDX-License-Identifier: GPL-3.0-only
#include "apple/encoder.h"
#include "apple/features.h"
#include "queue.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

// An arriving finger must survive coalescing and leave the first ID intact.
static void staggered_contact(void) {
    struct encoder e = {0};
    struct report r;
    struct frame f = {.n = 1,
                      .time_us = 1000,
                      .events = {{.id = 33, .slot = 0, .phase = DOWN, .x = 450, .y = 512}}};
    assert(apple_frame(&e, &f, &r));
    uint8_t first = r.data[19];
    f.events[0].phase = MOVE;
    for (unsigned i = 1; i <= 120; i++) {
        f.time_us += 8300;
        f.events[0].y++;
        assert(apple_frame(&e, &f, &r) && r.data[19] == first);
    }
    f.time_us += 10000;
    f.n = 2;
    f.events[1] = (struct point){.id = 34, .slot = 1, .phase = DOWN, .x = 860, .y = 632};
    assert(transition(&f));
    assert(apple_frame(&e, &f, &r) && r.len == 29 && r.data[19] == first);
    uint8_t second = r.data[28];
    assert(first != second && r.data[14] >> 5 == 4 && r.data[23] >> 5 == 3);
    f.events[1].phase = MOVE;
    for (unsigned i = 0; i < 200; i++) {
        f.time_us += 10000;
        f.events[0].y--;
        f.events[1].y--;
        assert(apple_frame(&e, &f, &r) && r.len == 29 && r.data[19] == first &&
               r.data[28] == second);
        assert(r.data[14] >> 5 == 4 && r.data[23] >> 5 == 4);
    }
}

int main(void) {
    staggered_contact();
    struct encoder e = {0};
    struct frame f = {.time_us = 1000, .n = 4};
    struct report r;
    uint8_t ids[SLOTS];
    for (int i = 0; i < 4; i++)
        f.events[i] = (struct point){.slot = i, .id = 1 + i, .phase = DOWN};
    assert(apple_frame(&e, &f, &r) && r.active && r.len == 47 && !r.data[0]);
    assert(r.data[8] == 12 && r.data[6] == 3 && (r.data[14] >> 5) == 3);
    for (int i = 0; i < 4; i++) {
        ids[i] = r.data[19 + 9 * i];
        f.events[i].phase = HOLD;
    }
    f.events[1].phase = LIFT;
    f.events[4] = (struct point){.slot = 4, .id = 17, .phase = DOWN, .x = 1024, .y = 1024};
    f.n = 5;
    assert(apple_frame(&e, &f, &r) && r.active && r.len == TOUCH_BYTES && TOUCH_MTU == 59);
    assert((r.data[23] >> 5) == 7 && !r.data[24] && r.data[28] == ids[1]);
    assert((r.data[50] >> 5) == 3 && r.data[55] != ids[1]);
    for (unsigned i = 0; i < 4; i++)
        assert(ids[i] == r.data[19 + 9 * i]);
    struct report onset = r;
    assert(apple_approach(&onset, 100) && onset.data[50] >> 5 == 1);
    assert(onset.data[23] >> 5 == 7 && onset.len == TOUCH_BYTES);
    apple_make(&onset, 108);
    assert(onset.len == 47 && onset.data[41] >> 5 == 3 && onset.data[46] == r.data[55]);
    assert(memcmp(onset.data + 11, r.data + 11, 9) == 0);
    assert(memcmp(onset.data + 20, r.data + 29, 27) == 0);
    assert(apple_approach(&onset, (1u << 21) - 1));
    assert(onset.data[10] == 255);
    apple_make(&onset, 1u << 21);
    assert(onset.data[8] == 4 && !onset.data[9] && !onset.data[10]);
    f.n = 4;
    f.events[1] = f.events[4];
    f.events[1].phase = MOVE;
    assert(apple_frame(&e, &f, &r) && (r.data[23] >> 5) == 4);
    f.events[0].phase = CANCEL;
    assert(!apple_frame(&e, &f, &r));
    for (unsigned i = 0; i < 4; i++)
        f.events[i].phase = LIFT;
    assert(apple_frame(&e, &f, &r) && !r.active && r.data[6] == 2);
    apple_tail(&r, 1, 11);
    assert((r.data[14] >> 5) == 7 && r.data[8] == 92);
    apple_tail(&r, 2, 11);
    assert(!(r.data[14] & 0xfc) && r.len == 47);
    apple_tail(&r, 3, 21);
    assert(r.len == 11 && r.data[8] == 172);
    for (unsigned i = 0; i < 48; i++) {
        f.n = 1;
        f.events[0].phase = DOWN;
        f.events[0].id = 100 + i;
        assert(apple_frame(&e, &f, &r) && (r.data[19] & 15));
        f.events[0].phase = LIFT;
        assert(apple_frame(&e, &f, &r));
    }
    struct pending q = {0};
    f.events[0].phase = DOWN;
    assert(push(&q, &f) == ADDED);
    f.events[0].phase = MOVE;
    assert(push(&q, &f) == ADDED && push(&q, &f) == ADDED);
    adapt(&q, 2000, 15000, 0, false);
    assert(q.congested && push(&q, &f) == REPLACED && q.count == 3);
    f.gap = true;
    assert(push(&q, &f) == ADDED);
    f.events[0].phase = LIFT;
    for (unsigned i = q.count; i < CONFIG_TPS43_QUEUE_SIZE; i++)
        assert(push(&q, &f) == ADDED);
    assert(push(&q, &f) == LOST && at(&q, 0)->events[0].phase == DOWN);
    while (q.count)
        pop(&q);
    adapt(&q, 2002000, 15000, 0, false);
    assert(!q.congested);
    struct features state = {.mode = 1};
    uint8_t feature[MAX_FEATURE];
    assert(feature_read(&state, 0xdb, feature) == 71);
    feature_write(&state, 1, 0xd9);
    assert(feature_read(&state, 1, feature) == 4 && feature[2] == 16);
    puts("Apple live contacts, mixed five records, cancellation, tail, ID wrap, feature queries "
         "and queue pressure passed");
}
