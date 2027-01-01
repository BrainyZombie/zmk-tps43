#pragma once
#include "sensor_config.h"
#include "track.h"

// The sensor service knows no transport or wire format. The consumer must copy
// what it needs and return promptly. Calls are serialized, including timeouts.
typedef void (*frame_handler)(const struct frame *frame);

// Runs continuously on the dedicated worker, including setup and recovery.
void sensor_run(const struct sensor_config *config, frame_handler publish);
