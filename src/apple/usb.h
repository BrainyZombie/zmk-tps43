// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "encoder.h"

// A nonzero token identifies a configured, awake host that read a feature.
unsigned apple_usb_ready(void);
unsigned apple_usb_session(void);
int apple_usb_send(unsigned session, const struct report *r);
