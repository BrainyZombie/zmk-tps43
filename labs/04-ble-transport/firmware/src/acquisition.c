#include "bus.h"
#include "cadence.h"
#include "clock.h"
#include "iqs.h"
#include "radio.h"
#include "session.h"
#include <zephyr/sys/printk.h>
#include <zmk/event_manager.h>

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

static void stream(struct sensor *sensor, const struct request *r) {
    struct packet packet = {.tag = {'T', '4', 'B', '4'},
                            .run = r->run,
                            .cadence = r->profile.cadence,
                            .lp2 = sensor->periods[4]};
    unsigned faults = 0;
    while (session_running()) {
        uint64_t start = now_us();
        struct sample sample;
        sensor_read(sensor, &sample);
        if (!session_running())
            break;
        encode_sample(&packet, &sample);
        packet.period_us = poll_period(packet.cadence, sample.mode, sample.cycle, !packet.error,
                                       sample.frame.n != 0, sensor->periods);
        raise_lab_sample((struct lab_sample){&packet, r->mode});

        bool fault = packet.error == READ_ERROR || packet.error == CLOSE_ERROR;
        faults = fault ? faults + 1 : 0;
        if (packet.error == RESET_SEEN || faults >= CONFIG_TPS43_MAX_FAULTS) {
            send_line("ERR halted");
            break;
        }
        uint32_t elapsed = now_us() - start;
        if (elapsed < packet.period_us)
            k_usleep(packet.period_us - elapsed);
        else
            packet.immediate++;
    }
}

void acquire(const struct request *r) {
    struct sensor sensor;
    if (bus_init()) {
        send_line("ERR i2c");
        return;
    }
    int err = -EIO;
    for (unsigned attempt = 0; attempt < 4 && err && session_running(); attempt++) {
        if (attempt)
            k_msleep(40);
        err = sensor_prepare(&sensor, &r->profile);
    }
    if (!session_running())
        return;
    if (err) {
        send_line("ERR sensor");
        return;
    }

    bool wireless = r->mode != USB;
    if (wireless && lab_radio_start(r->run, r->policy, r->token)) {
        send_line("ERR radio");
        return;
    }
    if (session_running()) {
        announce(r);
        bus_speed(r->profile.speed);
        stream(&sensor, r);
        bus_speed(BUS_100);
    }
    if (wireless)
        lab_radio_stop();
}
