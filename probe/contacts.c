// SPDX-License-Identifier: GPL-3.0-only
// Local diagnostic only. ABI follows ble-elan tools/padtest/src/macos/ffi.rs.
// Capture counts (including zero), transient contact IDs, state and geometry.
// Do not record device identifiers, absolute finger positions or key events.
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <string.h>

typedef struct {
    int frame;
    double stamp;
    int id, state, type, hand;
    float x, y, vx, vy, size;
    int unused;
    float angle, major, minor, mmx, mmy, mmvx, mmvy;
    int extra[2];
    float unk;
} touch;
_Static_assert(sizeof(touch) == 96 && offsetof(touch, id) == 16 && offsetof(touch, mmx) == 68,
               "ABI");
extern CFArrayRef MTDeviceCreateList(void);
extern io_service_t MTDeviceGetService(void *);
extern int MTDeviceGetFamilyID(void *, int *);
extern bool MTDeviceIsBuiltIn(void *);
extern int MTDeviceGetSensorSurfaceDimensions(void *, int *, int *);
extern void MTRegisterContactFrameCallback(void *,
                                           int (*)(void *, const touch *, int, double, int));
extern int MTDeviceStart(void *, int);
struct pad {
    void *dev;
    double w, h;
    const char *name;
};
static struct pad pads[3] = {{.name = "built-in"}, {.name = "TPS43"}, {.name = "other-route"}};

// Use the native service's registry ancestry. Both routes advertise the same
// family and dimensions, and the ordering of MTDeviceCreateList is arbitrary.
static int route(void *device, bool usb) {
    io_service_t service = MTDeviceGetService(device);
    if (!service)
        return -1;
    CFTypeRef transport = IORegistryEntrySearchCFProperty(
        service, kIOServicePlane, CFSTR("Transport"), kCFAllocatorDefault,
        kIORegistryIterateParents | kIORegistryIterateRecursively);
    if (!transport)
        return -1;
    int index = -1;
    if (CFEqual(transport, CFSTR("USB")))
        index = usb ? 1 : 2;
    if (CFEqual(transport, CFSTR("Bluetooth Low Energy")))
        index = usb ? 2 : 1;
    CFRelease(transport);
    return index;
}

static int frame(void *dev, const touch *t, int n, double stamp, int number) {
    if (n < 0 || n > 16 || (!t && n))
        return 0;
    struct pad *p = dev == pads[0].dev ? &pads[0] : dev == pads[1].dev ? &pads[1] : &pads[2];
    if (dev != p->dev)
        return 0;
    double ts = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) * 1e-9;
    double distance = n == 2 ? hypot((t[0].x - t[1].x) * p->w, (t[0].y - t[1].y) * p->h) : 0;
    flockfile(stderr);
    fprintf(stderr, "%.6f %s %d %.6f %d %.2f", ts, p->name, number, stamp, n, distance);
    for (int i = 0; i < n; i++) {
        fprintf(stderr, " %d/%d/%d/%d/%.3f/%.3f/%.3f", t[i].id, t[i].state, t[i].type, t[i].hand,
                t[i].size, t[i].major, t[i].minor);
    }
    fputc('\n', stderr);
    funlockfile(stderr);
    return 0;
}

int main(int argc, char **argv) {
    bool usb = argc == 3 && !strcmp(argv[2], "--usb");
    bool external_only = usb || (argc == 3 && !strcmp(argv[2], "--tps43"));
    if (argc > 2 && !external_only)
        return 1;
    int duration = argc >= 2 ? atoi(argv[1]) : 0;
    if (duration < 0 || duration > 180)
        return 1;
    CFArrayRef list = MTDeviceCreateList();
    if (!list)
        return 2;
    for (int i = 0; i < CFArrayGetCount(list); i++) {
        void *d = (void *)CFArrayGetValueAtIndex(list, i);
        if (!d)
            continue;
        int f = 0, w = 0, h = 0;
        MTDeviceGetFamilyID(d, &f);
        MTDeviceGetSensorSurfaceDimensions(d, &w, &h);
        int which = MTDeviceIsBuiltIn(d) ? 0 : 1;
        if (!which && external_only)
            continue;
        if (which && !(f == 129 && w == 15000 && h == 9000))
            continue;
        if (which) {
            which = route(d, usb);
            if (which < 0)
                return 5;
        }
        struct pad *p = &pads[which];
        if (p->dev || w <= 0 || h <= 0)
            return 3;
        p->dev = d;
        p->w = w / 100.;
        p->h = h / 100.;
        fprintf(stderr, "# %s %.2f x %.2f\n", p->name, p->w, p->h);
    }
    if ((!external_only && !pads[0].dev) || !pads[1].dev)
        return 4;
    fprintf(stderr, "# selected=%s other_observed=%d\n", usb ? "USB" : "BLE", !!pads[2].dev);
    if (!duration)
        return 0;
    for (int i = external_only ? 1 : 0; i < 3; i++) {
        if (!pads[i].dev)
            continue;
        MTRegisterContactFrameCallback(pads[i].dev, frame);
        MTDeviceStart(pads[i].dev, 0);
    }
    CFRunLoopRunInMode(kCFRunLoopDefaultMode, duration, false);
    return 0;
}
