#pragma once
#include "wire.h"
#include <zephyr/kernel.h>
int lab_radio_start(uint32_t run, enum policy policy, const uint8_t token[16]);
void lab_radio_offer(struct packet *p);
void lab_radio_stop(void);
void lab_radio_pressure(void);
