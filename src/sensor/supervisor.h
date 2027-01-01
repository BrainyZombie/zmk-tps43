#pragma once
#include "sensor_config.h"
#include "track.h"

// The sensor service knows no transport or wire format. The consumer must copy
// what it needs and return promptly. Calls are serialized, including timeouts.
struct sample {
    struct frame frame;
    uint32_t period_us;
    uint8_t mode, cycle;
    bool retried, missed, immediate, bus_fault;
};

struct sensor_sink {
    void *context;
    bool (*running)(void);
    bool (*ready)(void *context);
    void (*publish)(void *context, const struct sample *sample);
};

// Call on the dedicated sensor worker. Initial setup and later recovery use
// the same guarded path. ready runs once after the first successful readback.
void sensor_run(const struct sensor_config *config, const struct sensor_sink *sink);
