#include "adaptive.h"
#include "cadence.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    const uint8_t rates[] = {6, 50, 50, 80, 160};
    assert(poll_period(FIXED, 4, 160, true, false, rates) == CONFIG_TPS43_IDLE_FLOOR_US);
    assert(poll_period(FOLLOW, 4, 160, true, false, rates) == 160000);
    assert(poll_period(FOLLOW, 2, 50, true, false, rates) == 50000);
    assert(poll_period(FOLLOW, 3, 50, true, false, rates) == 80000);
    assert(poll_period(FOLLOW, 0, 8, true, true, rates) == 8000 - CONFIG_TPS43_ACTIVE_LEAD_US);
    assert(poll_period(FOLLOW, 0, 160, true, true, rates) == CONFIG_TPS43_ACTIVE_FLOOR_US);
    assert(poll_period(FOLLOW, 4, 160, false, false, rates) == CONFIG_TPS43_IDLE_FLOOR_US);
    assert(poll_period(FOLLOW, 1, 50, true, true, rates) == CONFIG_TPS43_IDLE_FLOOR_US);
    const uint8_t deep[] = {6, 50, 50, 80, 250};
    assert(poll_period(FOLLOW, 4, 250, true, false, deep) == 250000);
    struct delivery d = {0};
    struct backlog q = {0};
    uint32_t t = UINT32_MAX - 5000;
    struct packet p = {.seq = 1, .enqueue_us = t, .slot = {{.id = 1, .phase = DOWN}}};
    assert(offer(&q, &p, ALL));
    p.slot[0].phase = MOVE;
    for (unsigned i = 2; i <= 4; i++) {
        p.seq = i;
        assert(offer(&q, &p, ALL));
    }
    update_delivery(&d, &q, t + 18000, 15000, 0, false);
    assert(d.reason == BACKLOG && d.switches == 1);
    prune(&d, &q, t + 19000, 15000);
    assert(front(&q)->seq == 1);
    pop(&q);
    p.slot[0].phase = LIFT;
    p.seq = 5;
    assert(offer(&q, &p, LATEST));
    prune(&d, &q, t + 20000, 15000);
    assert(d.expired == 3 && q.count == 1 && front(&q)->seq == 5);
    pop(&q);
    uint32_t restore = t + 18000 + 1000u * CONFIG_TPS43_RECOVERY_MS;
    update_delivery(&d, &q, restore - 1, 15000, 0, false);
    assert(d.reason == BACKLOG);
    update_delivery(&d, &q, restore, 15000, 0, false);
    assert(!d.reason && d.switches == 2);
    update_delivery(&d, &q, 100, 15000, 0, true);
    assert(d.reason == HOST_DELAY);
    for (unsigned i = 0; i < 100000; i++) {
        p.seq = i;
        p.slot[0].phase = MOVE;
        assert(offer(&q, &p, LATEST));
    }
    assert(q.count == 1 && q.replaced == 99999 && front(&q)->seq == 99999);
    puts("Cadence, pressure, 32-bit rollover, expiry, ordered edges and recovery passed");
}
