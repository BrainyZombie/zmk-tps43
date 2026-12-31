// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "protocol.h"
#include <zephyr/bluetooth/conn.h>

void describe_link(char *buf, size_t size);
int run_trace(enum trace t);
