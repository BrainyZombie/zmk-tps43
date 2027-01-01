#include "supervisor.h"
#include "bus.h"
#include "cadence.h"
#include "clock.h"
#include "iqs.h"

#define STALE_US (CONFIG_TPS43_CONTACT_TIMEOUT_MS * 1000u)
enum { FIRST_RETRY_MS = 40, RESET_SETTLE_MS = 900, STOP_CHECK_MS = 25 };

// The deadline can expire during a blocked TWIM transaction. Never hold the
// contact lock for a bus operation, recovery delay or Bluetooth transmission.
struct contacts {
    struct tracker tracker;
    const struct sensor_sink *sink;
    uint64_t cancelled_at;
    struct k_mutex lock;
    struct k_work_delayable expiry;
};

static void end_contacts(struct contacts *c, uint64_t now, enum validity cause) {
    struct sample s = {.mode = 7, .period_us = CONFIG_TPS43_IDLE_FLOOR_US};
    bool emit = cause == STALE ? expire_contacts(&c->tracker, &s.frame, now, STALE_US)
                               : cancel_contacts(&c->tracker, &s.frame, now, cause);
    if (emit) {
        c->cancelled_at = now;
        c->sink->publish(c->sink->context, &s);
    }
}

static void timeout(struct k_work *work) {
    struct contacts *c = CONTAINER_OF(k_work_delayable_from_work(work), struct contacts, expiry);
    k_mutex_lock(&c->lock, K_FOREVER);
    end_contacts(c, now_us(), STALE);
    k_mutex_unlock(&c->lock);
}

// Polling and recovery both stay interruptible by stream cancellation.
static void pause_retry(const struct sensor_sink *sink, unsigned ms) {
    while (ms && sink->running()) {
        unsigned step = MIN(ms, STOP_CHECK_MS);
        k_msleep(step);
        ms -= step;
    }
}

struct recovery {
    unsigned delay_ms;
    bool reset_attempted;
};

static void backoff(struct recovery *state, const struct sensor_sink *sink) {
    pause_retry(sink, state->delay_ms);
    state->delay_ms = MIN(state->delay_ms * 2, CONFIG_TPS43_RETRY_MAX_MS);
}

static bool prepare(struct sensor *sensor, const struct sensor_config *config,
                    const struct sensor_sink *sink, struct recovery *state) {
    while (sink->running()) {
        int rc = bus_init();
        if (!rc) {
            bus_speed(BUS_100);
            rc = sensor_prepare(sensor, config->touch, config->idle);
        }
        if (!rc)
            return true;
        if (rc == IQS_LEGACY_MANUAL && !state->reset_attempted && sink->running()) {
            // One reset at most per outage. Even a failed window close can
            // follow a successful reset write, so allow time to settle.
            state->reset_attempted = true;
            (void)sensor_reset_stale();
            pause_retry(sink, RESET_SETTLE_MS);
        } else {
            backoff(state, sink);
        }
    }
    return false;
}

static bool bad_report(const struct sample *s) {
    enum validity error = s->frame.error;
    return s->bus_fault || error == ALIGNMENT || error == MODE || error == COUNT || error == RANGE;
}

static bool poll_once(struct contacts *c, const struct sensor *sensor, enum cadence cadence,
                      unsigned *faults, bool *immediate) {
    uint64_t start = now_us();
    struct reading r;
    sensor_read(&r);
    if (!c->sink->running())
        return false;

    k_mutex_lock(&c->lock, K_FOREVER);
    // If closing the window blocked past a timeout, the old measurement
    // predates the cancellation. Never bring it back as a new finger.
    if (r.time_us < c->cancelled_at) {
        if (!r.read_rc && !r.close_rc && !(r.data[15] & 0x80)) {
            k_mutex_unlock(&c->lock);
            return true;
        }
        r.time_us = now_us();
    }
    // Check again here in case the deadline worker was delayed. A late
    // valid reading can create a fresh DOWN in the same poll as a CANCEL.
    end_contacts(c, r.time_us, STALE);
    struct sample s = {
        .retried = r.retried, .immediate = *immediate, .bus_fault = r.read_rc || r.close_rc};
    track(&c->tracker, &s.frame, sensor->limits, r.time_us, r.read_rc, r.close_rc, r.data);
    bool trusted = !r.read_rc && s.frame.error != ALIGNMENT;
    s.mode = trusted ? r.data[15] & 7 : 7;
    s.cycle = trusted ? r.data[12] : 0;
    s.missed = trusted && (r.data[16] & 8);
    s.period_us =
        poll_period(cadence, s.mode, s.cycle, !s.frame.error, s.frame.n != 0, sensor->periods);
    if (!s.frame.error && contacts_active(&c->tracker))
        k_work_reschedule(&c->expiry, K_TIMEOUT_ABS_US(r.time_us + STALE_US));
    c->sink->publish(c->sink->context, &s);
    *faults = bad_report(&s) ? *faults + 1 : 0;
    bool recover = s.frame.error == RESET_SEEN || *faults >= CONFIG_TPS43_MAX_FAULTS;
    if (recover)
        end_contacts(c, now_us(), OFFLINE);
    k_mutex_unlock(&c->lock);
    if (recover)
        return false;
    uint64_t elapsed = now_us() - start;
    *immediate = elapsed >= s.period_us;
    if (!*immediate)
        k_usleep(s.period_us - elapsed);
    return true;
}

void sensor_run(const struct sensor_config *config, const struct sensor_sink *sink) {
    struct sensor sensor;
    struct contacts contacts = {.sink = sink};
    k_mutex_init(&contacts.lock);
    k_work_init_delayable(&contacts.expiry, timeout);
    bool started = false;
    struct recovery recovery = {.delay_ms = FIRST_RETRY_MS};
    while (prepare(&sensor, config, sink, &recovery)) {
        if (!sink->running() || (!started && !sink->ready(sink->context)))
            break;
        started = true;
        bus_speed(config->speed);
        unsigned faults = 0;
        bool immediate = false;
        // A clean setup alone is insufficient if every first poll faults.
        while (sink->running() &&
               poll_once(&contacts, &sensor, config->cadence, &faults, &immediate)) {
            if (!faults)
                recovery = (struct recovery){.delay_ms = FIRST_RETRY_MS};
        }
        bus_speed(BUS_100);
        if (sink->running())
            backoff(&recovery, sink);
    }
    struct k_work_sync sync;
    k_work_cancel_delayable_sync(&contacts.expiry, &sync);
    end_contacts(&contacts, now_us(), STOPPED);
}
