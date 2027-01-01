// SPDX-License-Identifier: GPL-3.0-only
#include "control.h"
#include "apple/encoder.h"
#include "apple/service.h"
#include "clock.h"
#include "profile.h"
#include "queue.h"
#include "supervisor.h"
#include <zephyr/bluetooth/bluetooth.h>
#include <zmk/endpoints.h>
#include <zmk/events/endpoint_changed.h>
#include <zmk/event_manager.h>

struct telemetry stats;
static struct k_spinlock lock;
static struct pending queue;
static struct delivery metrics;

struct delivery delivery_snapshot(void) {
    struct delivery result;
    K_SPINLOCK(&lock) { result = metrics; }
    return result;
}
static unsigned epoch = 1, flight;
static bool accepting;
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
    atomic_inc(&stats.resets);
}
void output_reset(void) {
    K_SPINLOCK(&lock) { invalidate(); }
    wake(NULL);
}
void output_arm(bool enabled) {
    K_SPINLOCK(&lock) {
        if (enabled)
            metrics = (struct delivery){0};
        atomic_set(&stats.armed, enabled);
        invalidate();
    }
    wake(NULL);
}
static int changed(const zmk_event_t *event) {
    output_reset();
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(tps43_endpoint, changed);
ZMK_SUBSCRIPTION(tps43_endpoint, zmk_endpoint_changed);

static void publish(void *context, const struct sample *s) {
    const struct frame *f = &s->frame;
    unsigned active = 0;
    for (unsigned i = 0; i < f->n; i++) {
        enum phase p = f->events[i].phase;
        if (p == DOWN)
            atomic_inc(&stats.downs);
        if (p == LIFT)
            atomic_inc(&stats.lifts);
        if (p == CANCEL)
            atomic_inc(&stats.cancelled);
        if (p < LIFT)
            active++;
    }
    atomic_set(&stats.error, f->error);
    if (f->error) {
        atomic_inc(&stats.faults);
        if (f->n || f->error == RESET_SEEN || f->error == PALM || f->error == EXCESS) {
            atomic_clear(&stats.contacts);
            if (atomic_get(&stats.armed))
                output_reset();
        }
        return;
    }
    atomic_inc(&stats.valid);
    atomic_set(&stats.mode, s->mode);
    atomic_set(&stats.contacts, active);
    atomic_set(&stats.last_ms, f->time_us / 1000);
    bool notify = false;
    K_SPINLOCK(&lock) {
        if (accepting && f->time_us >= since &&
            (atomic_get(&stats.synced) ? f->n != 0 : f->n == 0)) {
            adapt(&queue, now_us(), budget, flight, false);
            enum queued result = push(&queue, f);
            if (result != ADDED)
                atomic_inc(&stats.dropped);
            metrics.peak_depth = MAX(metrics.peak_depth, queue.count);
            if (result == REPLACED)
                metrics.replaced++;
            if (result == LOST) {
                metrics.overflow++;
                invalidate();
            }
            notify = true;
        }
    }
    if (notify)
        wake(NULL);
}
static bool running(void) { return true; }
static bool ready(void *context) { return true; }
static const struct sensor_sink sink = {.running = running, .ready = ready, .publish = publish};
static void sample_thread(void *a, void *b, void *c) { sensor_run(&default_profile, &sink); }
K_THREAD_DEFINE(tps43_sensor, 4096, sample_thread, NULL, NULL, NULL, 7, 0, 500);

// Only the system workqueue owns the encoder and retained reference. On this
// Zephyr revision ATT allocates without blocking there. One submission per turn.
static struct {
    struct bt_conn *peer;
    unsigned generation, tail, attempts;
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
    atomic_set(&stats.paired, !zmk_ble_active_profile_is_open());
    atomic_set(&stats.sec, security);
    atomic_set(&stats.mtu, mtu);
    atomic_set(&stats.interval, ci.le.interval);
    atomic_set(&stats.subscribed, sub);
    atomic_set(&stats.selected, ble);
    *us = CLAMP(ci.le.interval * 1250u, CONFIG_TPS43_MIN_BUDGET_US, CONFIG_TPS43_MAX_BUDGET_US);
    atomic_set(&stats.latency, ci.le.latency);
    atomic_set(&stats.timeout, ci.le.timeout);
    atomic_set(&stats.budget, *us);
    return ble && sub && mtu >= TOUCH_MTU && atomic_get(&stats.armed);
}

static void abandon(void) {
    // Never turn CANCEL into an observed lift. A link teardown clears a held
    // gesture without completing a tap. macOS behavior needs hardware validation.
    if (tx.exposed)
        bt_conn_disconnect(tx.peer, BT_HCI_ERR_REMOTE_USER_TERM_CONN);
    bt_conn_unref(tx.peer);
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
    bool obsolete = false;
    K_SPINLOCK(&lock) {
        budget = us;
        if (tx.peer)
            obsolete = tx.generation != epoch || !usable || c != tx.peer;
        else if (usable && atomic_get(&stats.armed)) {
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
    if (!tx.peer) {
        later(250000);
        return;
    }

    struct frame f = {0};
    bool have = false, retry = false, lost = false;
    K_SPINLOCK(&lock) {
        if (epoch == tx.generation) {
            now = now_us();
            adapt(&queue, now, us, flight, false);
            atomic_set(&stats.pressure, queue.congested);
            while (queue.count && !transition(at(&queue, 0)) &&
                   ((queue.congested && queue.count > 1) || now - at(&queue, 0)->time_us > us)) {
                if (now - at(&queue, 0)->time_us > us)
                    metrics.late++;
                else
                    metrics.skipped++;
                pop(&queue);
                atomic_inc(&stats.dropped);
            }
            if (queue.count && now - at(&queue, 0)->time_us >= STALE_US) {
                metrics.stale++;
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
    int rc = bt_gatt_notify_cb(tx.peer, &params);
    K_SPINLOCK(&lock) {
        if (epoch == tx.generation) {
            if (rc) {
                metrics.failed++;
                if (flight)
                    flight--;
                adapt(&queue, now, us, flight, true);
            } else if (have) {
                // Sample time to selection for a successful submission, excluding tails.
                unsigned age = now - f.time_us;
                metrics.frames++;
                metrics.max_us = MAX(metrics.max_us, age);
                metrics.over5 += age > 5000;
                metrics.over10 += age > 10000;
                metrics.over15 += age > 15000;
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
    atomic_inc(&stats.sent);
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
