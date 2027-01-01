#pragma once
#include "sensor_config.h"

_Static_assert(sizeof(struct sensor_config) == 13, "CDC profile layout");
extern const struct sensor_config default_profile;
bool valid_profile(const struct sensor_config *profile);
