#pragma once
#include "profile.h"
#include "track.h"

struct sensor {
    struct limits limits;
    struct tracker tracker;
    uint8_t periods[5]; // indexed by IQS mode
};

struct sample {
    struct frame frame;
    uint8_t mode, cycle;
    bool retried, missed;
};

int sensor_prepare(struct sensor *sensor, const struct lab_profile *profile);
void sensor_read(struct sensor *sensor, struct sample *sample);
