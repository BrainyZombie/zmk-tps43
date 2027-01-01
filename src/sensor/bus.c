#include "bus.h"
#include <hal/nrf_twim.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>

#define PAD DT_NODELABEL(pad)
BUILD_ASSERT(DT_SAME_NODE(DT_BUS(PAD), DT_NODELABEL(i2c0)), "Speed selection requires TWIM0");
static const struct device *const twim = DEVICE_DT_GET(DT_BUS(PAD));

int bus_init(void) { return device_is_ready(twim) ? 0 : device_init(twim); }

void bus_speed(enum bus_speed speed) {
    // nRF52840 anomaly 219: the 390 kHz workaround uses the raw frequency value.
    static const nrf_twim_frequency_t rates[] = {
        [BUS_100] = NRF_TWIM_FREQ_100K,
        [BUS_250] = NRF_TWIM_FREQ_250K,
        [BUS_390] = (nrf_twim_frequency_t)0x06200000,
    };
    nrf_twim_frequency_set(NRF_TWIM0, rates[speed]);
}

int bus_read(uint16_t reg, uint8_t *dst, unsigned len) {
    uint8_t address[] = {reg >> 8, reg};
    return i2c_write_read(twim, DT_REG_ADDR(PAD), address, sizeof address, dst, len);
}

int bus_write(uint16_t reg, uint8_t value) {
    uint8_t bytes[] = {reg >> 8, reg, value};
    return i2c_write(twim, bytes, sizeof bytes, DT_REG_ADDR(PAD));
}

void wait_retry(void) { k_busy_wait(CONFIG_TPS43_RETRY_US); }
