#pragma once
#include "sensor_config.h"

int bus_init(void);
void bus_speed(enum bus_speed speed);
int bus_read(uint16_t reg, uint8_t *dst, unsigned len);
int bus_write(uint16_t reg, uint8_t value);
void wait_retry(void);
