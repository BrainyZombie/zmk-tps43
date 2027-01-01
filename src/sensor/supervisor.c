#include "supervisor.h"
#include "bus.h"
#include "cadence.h"
#include "clock.h"
#include "iqs.h"

#define STALE_US (CONFIG_TPS43_CONTACT_TIMEOUT_MS * 1000u)
enum { FIRST_RETRY_MS = 40, RESET_SETTLE_MS = 900 };

// The deadline can expire during a blocked TWIM transaction. Never hold the
// contact lock for a bus operation, recovery delay or Bluetooth transmission.
struct contacts {
    struct tracker tracker;
    frame_handler publish;
    uint64_t cancelled_at;
    struct k_mutex lock;
    struct k_work_delayable expiry;
};

static void end_contacts(struct contacts *c, uint64_t now, enum validity cause) {
    struct frame frame;
    bool emit = cause == STALE ? expire_contacts(&c->tracker, &frame, now, STALE_US)
                               : cancel_contacts(&c->tracker, &frame, now, cause);
    if (emit) {
        c->cancelled_at = now;
        c->publish(&frame);
    }
}

static void timeout(struct k_work *work) {
    struct contacts *c = CONTAINER_OF(k_work_delayable_from_work(work), struct contacts, expiry);
    k_mutex_lock(&c->lock, K_FOREVER);
    end_contacts(c, now_us(), STALE);
    k_mutex_unlock(&c->lock);
}

struct recovery {
    unsigned delay_ms;
    bool reset_attempted;
};

static void backoff(struct recovery *state) {
    k_msleep(state->delay_ms);
    state->delay_ms = MIN(state->delay_ms * 2, CONFIG_TPS43_RETRY_MAX_MS);
}

static void prepare(struct sensor *sensor, const struct sensor_config *config,
                    struct recovery *state) {
    for (;;) {
        int rc = bus_init();
        if (!rc) {
            bus_speed(BUS_100);
            rc = sensor_prepare(sensor, config->touch, config->idle);
        }
        if (!rc)
            return;
        if (rc == IQS_LEGACY_MANUAL && !state->reset_attempted) {
            // One reset at most per outage. Even a failed window close can
            // follow a successful reset write, so allow time to settle.
            state->reset_attempted = true;
            (void)sensor_reset_stale();
            k_msleep(RESET_SETTLE_MS);
        } else {
            backoff(state);
        }
    }
}

static bool poll_once(struct contacts *c, const struct sensor *sensor, enum cadence cadence,
                      unsigned *faults) {
    uint64_t start = now_us();
    struct reading r;
    sensor_read(&r);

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
    struct frame frame;
    track(&c->tracker, &frame, sensor->limits, r.time_us, r.read_rc, r.close_rc, r.data);
    enum validity error = frame.error;
    bool trusted = !r.read_rc && error != ALIGNMENT;
    unsigned period = poll_period(cadence, trusted ? r.data[15] & 7 : 7, trusted ? r.data[12] : 0,
                                  !error, frame.n != 0, sensor->periods);
    if (!error && contacts_active(&c->tracker))
        k_work_reschedule(&c->expiry, K_TIMEOUT_ABS_US(r.time_us + STALE_US));
    c->publish(&frame);
    bool bad = r.read_rc || r.close_rc || error == ALIGNMENT || error == MODE ||
               error == COUNT || error == RANGE;
    *faults = bad ? *faults + 1 : 0;
    bool recover = error == RESET_SEEN || *faults >= CONFIG_TPS43_MAX_FAULTS;
    if (recover)
        end_contacts(c, now_us(), OFFLINE);
    k_mutex_unlock(&c->lock);
    if (recover)
        return false;
    uint64_t elapsed = now_us() - start;
    if (elapsed < period)
        k_usleep(period - elapsed);
    return true;
}

void sensor_run(const struct sensor_config *config, frame_handler publish) {
    struct sensor sensor;
    struct contacts contacts = {.publish = publish};
    k_mutex_init(&contacts.lock);
    k_work_init_delayable(&contacts.expiry, timeout);
    struct recovery recovery = {.delay_ms = FIRST_RETRY_MS};
    for (;;) {
        prepare(&sensor, config, &recovery);
        bus_speed(config->speed);
        unsigned faults = 0;
        // A clean setup alone is insufficient if every first poll faults.
        while (poll_once(&contacts, &sensor, config->cadence, &faults)) {
            if (!faults)
                recovery = (struct recovery){.delay_ms = FIRST_RETRY_MS};
        }
        bus_speed(BUS_100);
        backoff(&recovery);
    }
}
