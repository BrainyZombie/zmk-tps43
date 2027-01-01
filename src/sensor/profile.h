#pragma once
#include "sensor_config.h"

_Static_assert(sizeof(struct sensor_config) == 13, "linked profile layout");
extern const struct sensor_config default_profile;
