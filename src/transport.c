// SPDX-License-Identifier: GPL-3.0-only
#include "apple/encoder.h"
#include "apple/service.h"
#include "apple/usb.h"
#include "clock.h"
#include "control.h"
#include "profile.h"
#include "queue.h"
#include "supervisor.h"
#include <string.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zmk/endpoints.h>
#include <zmk/event_manager.h>
#include <zmk/events/endpoint_changed.h>

struct touch_status stats;
static struct k_spinlock lock;
static struct pending queue;
static unsigned epoch = 1, flight;
// A deliberate CDC disarm holds across route changes for maintenance and
// trials. Normal operation needs no USB command. Only the selected route arms
// touch.
static bool accepting, inhibited, wired;
static uint64_t since;
static unsigned budget = CONFIG_TPS43_MIN_BUDGET_US;
#define STALE_US (CONFIG_TPS43_CONTACT_TIMEOUT_MS * 1000u)

static void pump(struct k_work *work);
K_WORK_DEFINE(sender, pump);
static void wake(struct k_timer *timer) { k_work_submit(&sender); }
K_TIMER_DEFINE(alarm_timer, wake, NULL);

static void invalidate(void) {
    epoch++;
    accepting = false;
    flight = queue.head = queue.count = 0;
    queue.congested = false;
    atomic_clear(&stats.synced);
}
void output_reset(void) {
    K_SPINLOCK(&lock) { invalidate(); }
    wake(NULL);
}
void output_wake(void) { wake(NULL); }
static void link_changed(bool usb) {
    K_SPINLOCK(&lock) {
        if (accepting && wired == usb)
            invalidate();
    }
    wake(NULL);
}
void output_usb_changed(void) { link_changed(true); }
void output_ble_changed(void) { link_changed(false); }

#ifdef CONFIG_TPS43_PRESSURE_PROBE
// Only an explicit disarm allows recording. Polls drain at most eight records
// and renew a bounded sample budget. Nothing writes unsolicited CDC traffic.
struct observation {
    uint32_t seq, us, id;
    uint16_t x, y, strength;
    uint8_t area, flags; // gap | error (4 bits) | active count (3 bits)
};
BUILD_ASSERT(sizeof(struct observation) == 20 && OFFLINE < 16);
static struct observation samples[32];
static uint32_t sequence;
static unsigned buffered, remaining;

static void observe(const struct frame *f) {
    struct observation s = {.us = (uint32_t)f->time_us,
                            .flags = (f->gap ? 128 : 0) | (f->error << 3)};
    const struct point *point = NULL;
    for (unsigned i = 0; !f->error && i < f->n; i++) {
        if (f->events[i].phase < LIFT) {
            point = &f->events[i];
            s.flags++;
        }
    }
    if ((s.flags & 7) == 1) {
        s.id = point->id;
        s.x = point->x;
        s.y = point->y;
        s.strength = point->strength;
        s.area = point->area;
    }
    K_SPINLOCK(&lock) {
        if (remaining) {
            remaining--;
            s.seq = sequence++;
            samples[s.seq % ARRAY_SIZE(samples)] = s;
            buffered = MIN(buffered + 1, ARRAY_SIZE(samples));
        }
    }
}

void pressure_read(char line[360], bool start) {
    struct observation batch[8];
    unsigned n = 0;
    const char *error = NULL;
    K_SPINLOCK(&lock) {
        if (!inhibited) {
            error = "DISARM FIRST";
        } else if (!start && !remaining) {
            error = "EXPIRED";
        } else {
            if (start)
                buffered = sequence = 0;
            remaining = 128;
            while (buffered && n < ARRAY_SIZE(batch)) {
                batch[n++] = samples[(sequence - buffered) % ARRAY_SIZE(samples)];
                buffered--;
            }
        }
    }
    if (error) {
        strcpy(line, error);
        return;
    }
    // nRF52840 little endian. Encode after releasing the sensor lock.
    static const char hex[] = "0123456789abcdef";
    const uint8_t *bytes = (const uint8_t *)batch;
    *line++ = 'P';
    for (unsigned i = 0; i < n * sizeof(batch[0]); i++) {
        *line++ = hex[bytes[i] >> 4];
        *line++ = hex[bytes[i] & 15];
    }
    *line = 0;
}
#endif

#ifndef CONFIG_TPS43_DAILY
void output_arm(bool enabled) {
    K_SPINLOCK(&lock) {
#ifdef CONFIG_TPS43_PRESSURE_PROBE
        remaining = buffered = 0;
#endif
        inhibited = !enabled;
        atomic_set(&stats.armed,
                   enabled && (atomic_get(&stats.selected) || atomic_get(&stats.feature)));
        invalidate();
    }
    wake(NULL);
}
#endif
static int changed(const zmk_event_t *event) {
    output_reset();
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(tps43_endpoint, changed);
ZMK_SUBSCRIPTION(tps43_endpoint, zmk_endpoint_changed);

static void publish(const struct frame *f) {
#ifdef CONFIG_TPS43_PRESSURE_PROBE
    observe(f);
#endif
#ifndef CONFIG_TPS43_DAILY
    atomic_set(&stats.error, f->error);
#endif
    if (f->error) {
#ifndef CONFIG_TPS43_DAILY
        atomic_inc(&stats.faults);
#endif
        if (f->n || f->error == RESET_SEEN || f->error == PALM || f->error == EXCESS) {
#ifndef CONFIG_TPS43_DAILY
            atomic_clear(&stats.contacts);
#endif
            if (atomic_get(&stats.armed))
                output_reset();
        }
        return;
    }
#ifndef CONFIG_TPS43_DAILY
    unsigned active = 0;
    for (unsigned i = 0; i < f->n; i++)
        active += f->events[i].phase < LIFT;
    atomic_set(&stats.contacts, active);
    atomic_set(&stats.last_ms, f->time_us / 1000);
    atomic_inc(&stats.valid);
#endif
    bool notify = false;
    K_SPINLOCK(&lock) {
        if (accepting && f->time_us >= since &&
            (atomic_get(&stats.synced) ? f->n != 0 : f->n == 0)) {
            adapt(&queue, now_us(), budget, flight, false);
            enum queued result = push(&queue, f);
#ifndef CONFIG_TPS43_DAILY
            if (result != ADDED)
                atomic_inc(&stats.dropped);
#endif
            if (result == LOST)
                invalidate();
            notify = true;
        }
    }
    if (notify)
        wake(NULL);
}
static void sample_thread(void *a, void *b, void *c) { sensor_run(&default_profile, publish); }
K_THREAD_DEFINE(tps43_sensor, 4096, sample_thread, NULL, NULL, NULL, 7, 0, 500);

// Only the system workqueue owns the encoder and retained reference. On this
// Zephyr revision ATT allocates without blocking there. One submission per
// turn.
static struct {
    struct bt_conn *peer;
    unsigned generation, tail, attempts, usb;
    uint64_t end, due, last_us;
    struct encoder enc;
    struct report last;
    bool exposed;
} tx;

static void completed(struct bt_conn *c, void *generation) {
    K_SPINLOCK(&lock) {
        if ((uintptr_t)generation == epoch && flight)
            flight--;
    }
    wake(NULL);
}

static bool inspect_link(struct bt_conn *c, unsigned *us) {
    struct bt_conn_info ci = {0};
    bool connected = c && !bt_conn_get_info(c, &ci) && ci.role == BT_CONN_ROLE_PERIPHERAL &&
                     ci.state == BT_CONN_STATE_CONNECTED;
    unsigned security = connected ? bt_conn_get_security(c) : 0;
    unsigned mtu = connected ? bt_gatt_get_mtu(c) : 0;
    bool sub = security >= BT_SECURITY_L2 &&
               bt_gatt_is_subscribed(c, touch_attribute(), BT_GATT_CCC_NOTIFY);
    struct zmk_endpoint_instance selected = zmk_endpoint_get_selected();
    bool ble = selected.transport == ZMK_TRANSPORT_BLE &&
               selected.ble.profile_index == zmk_ble_active_profile_index();
    bool paired = !zmk_ble_active_profile_is_open();
#ifndef CONFIG_TPS43_DAILY
    atomic_set(&stats.paired, paired);
    atomic_set(&stats.sec, security);
    atomic_set(&stats.mtu, mtu);
    atomic_set(&stats.interval, ci.le.interval);
    atomic_set(&stats.subscribed, sub);
#endif
    atomic_set(&stats.selected, ble);
    atomic_set(&stats.wired, selected.transport == ZMK_TRANSPORT_USB);
    *us = CLAMP(ci.le.interval * 1250u, CONFIG_TPS43_MIN_BUDGET_US, CONFIG_TPS43_MAX_BUDGET_US);
    return ble && paired && sub && mtu >= TOUCH_MTU;
}

// USB shares a cable with recovery and Studio. Never disconnect it to cancel.
// Clear each record's type, state and shape in place, then send a bare header.
// No synthesized state-7 lift or button. Verify tap rejection on the Mac.
static struct {
    unsigned session;
    struct report report;
} clearing;

static void abandon(void) {
    if (tx.peer) {
        if (tx.exposed)
            bt_conn_disconnect(tx.peer, BT_HCI_ERR_REMOTE_USER_TERM_CONN);
        bt_conn_unref(tx.peer);
    } else if (tx.usb && tx.exposed) {
        clearing.session = tx.usb;
        clearing.report = tx.last;
        clearing.report.active = false;
        for (unsigned i = HEADER_BYTES; i < clearing.report.len; i += RECORD_BYTES) {
            clearing.report.data[i + 3] &= 3;
            memset(&clearing.report.data[i + 4], 0, 4);
        }
    }
    uint8_t next = tx.enc.next;
    memset(&tx, 0, sizeof tx);
    tx.enc.next = next;
    output_reset();
}

static void later(unsigned us) { k_timer_start(&alarm_timer, K_USEC(MAX(us, 100u)), K_NO_WAIT); }

static void pump(struct k_work *work) {
    struct bt_conn *c = zmk_ble_active_profile_conn();
    unsigned us;
    bool usable = inspect_link(c, &us);
    uint64_t now = now_us();
    unsigned ready = apple_usb_ready();
    // The old host may be asleep. Retry its clear on resume, never on a new host.
    // A stalled USB endpoint must not block BLE or the recovery thread.
    if (clearing.session && clearing.session != apple_usb_session())
        clearing.session = 0;
    if (clearing.session && ready == clearing.session) {
        struct report *r = &clearing.report;
        apple_tail(r, 1, now / 1000);
        if (!apple_usb_send(ready, r)) {
#ifndef CONFIG_TPS43_DAILY
            atomic_inc(&stats.usb_tx);
#endif
            if (r->len == HEADER_BYTES)
                clearing.session = 0;
            else
                r->len = HEADER_BYTES;
        }
    }
    unsigned usb = atomic_get(&stats.wired) ? ready : 0;
#ifndef CONFIG_TPS43_DAILY
    atomic_set(&stats.feature, !!ready);
#endif
    if (usb) {
        usable = !clearing.session;
        us = CONFIG_TPS43_MIN_BUDGET_US;
    }
    bool obsolete = false;
    K_SPINLOCK(&lock) {
        atomic_set(&stats.armed, !inhibited && (atomic_get(&stats.selected) || usb));
        usable = usable && atomic_get(&stats.armed);
        budget = us;
        if (tx.peer || tx.usb)
            obsolete =
                tx.generation != epoch || !usable || usb != tx.usb || (tx.peer && c != tx.peer);
        else if (usable) {
            wired = usb != 0;
            tx.usb = usb;
            if (!wired)
                tx.peer = bt_conn_ref(c);
            tx.generation = epoch;
            since = now;
            accepting = true;
        }
    }
    if (c)
        bt_conn_unref(c);
    if (obsolete) {
        abandon();
        return;
    }
    if (!tx.peer && !tx.usb) {
        later(clearing.session && ready ? 2000 : 250000);
        return;
    }

    struct frame f = {0};
    bool have = false, retry = false, lost = false;
    K_SPINLOCK(&lock) {
        if (epoch == tx.generation) {
            now = now_us();
            adapt(&queue, now, us, flight, false);
            while (queue.count && !transition(at(&queue, 0)) &&
                   ((queue.congested && queue.count > 1) || now - at(&queue, 0)->time_us > us)) {
                pop(&queue);
#ifndef CONFIG_TPS43_DAILY
                atomic_inc(&stats.dropped);
#endif
            }
            if (queue.count && now - at(&queue, 0)->time_us >= STALE_US) {
                lost = true;
            } else if (flight >= (queue.congested ? 1 : CONFIG_TPS43_MAX_IN_FLIGHT))
                retry = true;
            else if (queue.count && (!tx.tail || tx.tail > 3)) {
                f = *at(&queue, 0);
                have = true;
            }
        }
    }
    if (lost) {
        abandon();
        return;
    }
    if (retry) {
        later(2000);
        return;
    }
    struct encoder enc = tx.enc;
    struct report r = tx.last;
    if (have) {
        struct frame timed = f;
        timed.time_us = MAX(timed.time_us, tx.last_us);
        if (!apple_frame(&enc, &timed, &r)) {
            abandon();
            return;
        }
    } else if (tx.tail) {
        if (now < tx.due) {
            later(tx.due - now);
            return;
        }
        apple_tail(&r, tx.tail, tx.due / 1000);
    } else {
        later(250000);
        return;
    }

    bool send = false;
    K_SPINLOCK(&lock) {
        if (epoch == tx.generation) {
            if (!tx.usb)
                flight++;
            send = true;
        }
    }
    if (!send) {
        wake(NULL);
        return;
    }
    struct bt_gatt_notify_params params = {.attr = touch_attribute(),
                                           .data = r.data,
                                           .len = r.len,
                                           .func = completed,
                                           .user_data = (void *)(uintptr_t)tx.generation};
    int rc = tx.usb ? apple_usb_send(tx.usb, &r) : bt_gatt_notify_cb(tx.peer, &params);
#ifndef CONFIG_TPS43_DAILY
    if (!rc)
        atomic_inc(tx.usb ? &stats.usb_tx : &stats.ble_tx);
#endif
    K_SPINLOCK(&lock) {
        if (epoch == tx.generation) {
            if (rc) {
                if (flight)
                    flight--;
                adapt(&queue, now, us, flight, true);
            } else if (have) {
                // An adjacent motion can have replaced the front while submitting.
                if (queue.count && at(&queue, 0)->time_us == f.time_us)
                    pop(&queue);
                if (!f.n)
                    atomic_set(&stats.synced, 1);
            }
        }
    }
    if (rc) {
        if ((rc == -EAGAIN || rc == -ENOMEM) && ++tx.attempts <= 3)
            later(2000);
        else
            abandon();
        return;
    }
    tx.attempts = 0;
    tx.last = r;
    tx.enc = enc;
    if (have) {
        tx.exposed = r.active || f.n;
        tx.tail = (!r.active && f.n) ? 1 : 0;
        tx.end = tx.last_us = MAX(f.time_us, tx.last_us);
        tx.due = tx.end + 10000;
    } else {
        tx.last_us = tx.due;
        if (tx.tail >= 3)
            tx.exposed = false;
        tx.tail++;
        if (tx.tail == 3)
            tx.due = tx.end + 20000;
        else if (tx.tail > 3)
            tx.due = now + 8000;
        if (tx.due > tx.end + 242000)
            tx.tail = 0;
    }
    wake(NULL);
}
static int start(void) {
    later(750000);
    return 0;
}
SYS_INIT(start, APPLICATION, 99);
