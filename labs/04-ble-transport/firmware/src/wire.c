#include "wire.h"
#include "supervisor.h"
#include <zephyr/sys/crc.h>

void seal(struct packet *p) { p->crc = crc32_ieee((uint8_t *)p, offsetof(struct packet, crc)); }

// Cumulative counters survive coalescing. Only CANCEL can accompany a rejected sample.
void encode_sample(struct packet *p, const struct sample *s) {
    const struct frame *f = &s->frame;
    p->seq++;
    p->us = f->time_us;
    p->flags = s->mode | (s->retried ? RETRY : 0) | (s->missed ? MISSED : 0) | (f->gap ? GAP : 0);
    p->error = f->error;
    p->health = f->health;
    p->period_us = s->period_us;
    p->immediate += s->immediate;
    p->cycle = s->cycle;
    p->valid += f->error == OK;
    p->missed += s->missed;
    p->retries += s->retried;
    p->retry_failed += f->error == READ_ERROR;
    p->palms += f->error == PALM;
    p->bus += s->bus_fault;
    memset(p->slot, 0, sizeof p->slot);
    for (unsigned i = 0; i < f->n; i++) {
        const struct point *e = &f->events[i];
        p->slot[e->slot] = (struct contact){e->id, e->x, e->y, e->strength, e->area, e->phase};
    }
}
