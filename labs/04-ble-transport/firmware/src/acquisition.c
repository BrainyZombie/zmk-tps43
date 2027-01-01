#include "radio.h"
#include "session.h"
#include "supervisor.h"
#include <zephyr/sys/printk.h>
#include <zmk/event_manager.h>

struct capture {
    const struct request *request;
    struct packet packet;
    bool wireless;
};

struct lab_sample {
    struct packet *p;
    enum mode mode;
};
ZMK_EVENT_DECLARE(lab_sample);
ZMK_EVENT_IMPL(lab_sample);
static int dispatch(const zmk_event_t *event) {
    struct lab_sample *s = as_lab_sample(event);
    if (s->mode != USB)
        lab_radio_offer(s->p);
    if (s->mode != BLE)
        send_sample(s->p);
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(transport, dispatch);
ZMK_SUBSCRIPTION(transport, lab_sample);

static void announce(const struct request *r) {
    char msg[64], touch[2 * sizeof r->profile.touch + 1], idle[2 * sizeof r->profile.idle + 1];
    bin2hex((const uint8_t *)&r->profile.touch, sizeof r->profile.touch, touch, sizeof touch);
    bin2hex((const uint8_t *)&r->profile.idle, sizeof r->profile.idle, idle, sizeof idle);
    snprintk(msg, sizeof msg, "READY %08x %s %u %s %u", r->run, touch, r->profile.cadence, idle,
             r->profile.speed);
    send_line(msg);
}

static bool ready(void *context) {
    struct capture *c = context;
    const struct request *r = c->request;
    if (r->mode != USB) {
        if (lab_radio_start(r->run, r->policy, r->token)) {
            send_line("ERR radio");
            return false;
        }
        c->wireless = true;
    }
    if (!session_running())
        return false;
    announce(r);
    return true;
}

static void publish(void *context, const struct sample *sample) {
    struct capture *c = context;
    // The client may already be reading the STOP or reset acknowledgement.
    if (!session_running())
        return;
    encode_sample(&c->packet, sample);
    raise_lab_sample((struct lab_sample){&c->packet, c->request->mode});
}

void acquire(const struct request *r) {
    if (!valid_profile(&r->profile)) {
        send_line("ERR sensor");
        return;
    }
    struct capture c = {.request = r,
                        .packet = {.tag = {'T', '4', 'B', '6'},
                                   .run = r->run,
                                   .cadence = r->profile.cadence,
                                   .lp2 = r->profile.idle.lp2}};
    const struct sensor_sink sink = {
        .context = &c, .running = session_running, .ready = ready, .publish = publish};
    sensor_run(&r->profile, &sink);
    if (c.wireless)
        lab_radio_stop();
}
