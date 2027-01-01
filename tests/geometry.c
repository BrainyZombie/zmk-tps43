// SPDX-License-Identifier: GPL-3.0-only
#include "apple/encoder.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static int axis(uint32_t value) { return (int)((value & 8191u) ^ 4096u) - 4096; }

int main(void) {
    struct encoder enc = {0};
    struct frame f = {.n = 1, .events = {{.id = 1, .strength = 2268, .area = 4}}};
    const int width = CONFIG_TPS43_APPLE_WIDTH_MM;
    const int height = CONFIG_TPS43_APPLE_HEIGHT_MM;
    for (int i = 0; i <= 1024; i++) {
        struct report r;
        f.events[0].x = f.events[0].y = i;
        f.events[0].phase = i ? MOVE : DOWN;
        assert(apple_frame(&enc, &f, &r));
        uint32_t word;
        memcpy(&word, r.data + HEADER_BYTES, sizeof word);
        int x = axis(word), y = axis(word >> 13);
        double raw = 0.5 - i / 1024.0;
        double dx = (x - 128) * 150.0 / 7612 - raw * width;
        double dy = (y + 54.5) * 90.0 / 5065 + raw * height;
        assert(dx > -0.01 && dx < 0.01 && dy > -0.01 && dy < 0.01);
        if (width == 150 && height == 90) {
            assert(x == -3678 + ((1024 - i) * 7612 + 512) / 1024);
            assert(y == 2478 - ((1024 - i) * 5065 + 512) / 1024);
        }
    }
    printf("All 1025 positions per axis passed at %d x %d mm\n", width, height);
}
