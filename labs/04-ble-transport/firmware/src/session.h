#pragma once
#include "profile.h"
#include "wire.h"

// Only this boundary uses the CDC byte layout. Controller settings are immutable
// for a run. Recovery commands never wait for a sensor or BLE operation.
struct __attribute__((packed)) request {
    uint32_t run;
    uint8_t mode, policy;
    struct sensor_config profile;
    uint8_t token[16];
};
_Static_assert(sizeof(struct request) == 35, "CDC start layout");

bool session_running(void);
void send_line(const char *line);
void send_sample(struct packet *p);
void acquire(const struct request *request);
