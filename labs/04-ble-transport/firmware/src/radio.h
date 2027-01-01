#pragma once
#include "wire.h"
#include <zephyr/kernel.h>
#include <zephyr/sys/crc.h>
static inline uint64_t now_us(void) { return k_ticks_to_us_floor64(k_uptime_ticks()); }
static inline void seal(struct packet *p) { p->crc = crc32_ieee((uint8_t *)p, sizeof *p - 4); }
int lab_radio_start(uint32_t run, enum policy policy, const uint8_t token[16]);
void lab_radio_offer(struct packet *p);
void lab_radio_stop(void);
void lab_radio_pressure(void);
