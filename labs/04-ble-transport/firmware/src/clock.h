#pragma once
#include <zephyr/kernel.h>
#include <zephyr/sys/util.h>
static inline uint64_t now_us(void) { return k_ticks_to_us_floor64(k_uptime_ticks()); }
