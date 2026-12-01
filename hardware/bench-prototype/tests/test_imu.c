/* The LSM6DSOX driver against a fake register map, and the rate meter. */
#include <math.h>
#include <string.h>

#include "check.h"
#include "ira_imu_lsm6dsox.h"

static uint8_t regs[128];
static int writes;
static int rd(void *ctx, uint8_t addr, uint8_t reg, uint8_t *data, int len) {
    (void)ctx;
    if (addr != LSM6DSOX_ADDR_LOW) return -1;
    memcpy(data, regs + reg, (size_t)len);
    return 0;
}
static int wr(void *ctx, uint8_t addr, uint8_t reg, uint8_t v) { (void)ctx; (void)addr; regs[reg] = v; writes++; return 0; }
static void put16(int reg, int16_t v) { regs[reg] = (uint8_t)(v & 0xFF); regs[reg + 1] = (uint8_t)((uint16_t)v >> 8); }

int main(void) {
    ira_i2c_t bus = {rd, wr, NULL, LSM6DSOX_ADDR_LOW};
    CHECK(!ira_lsm6dsox_init(&bus));                       /* no chip answers WHO_AM_I */
    regs[LSM6DSOX_WHO_AM_I] = LSM6DSOX_WHO_AM_I_VALUE;
    CHECK(ira_lsm6dsox_init(&bus));
    CHECK(regs[LSM6DSOX_CTRL1_XL] == 0x44 && regs[LSM6DSOX_CTRL2_G] == 0x4C && regs[LSM6DSOX_CTRL3_C] == 0x44);
    ira_i2c_t wrong = {rd, wr, NULL, LSM6DSOX_ADDR_HIGH};
    CHECK(!ira_lsm6dsox_init(&wrong));

    ira_imu_reading_t r;
    regs[LSM6DSOX_STATUS_REG] = 0;
    CHECK(!ira_lsm6dsox_read(&bus, &r));                   /* nothing new yet */
    regs[LSM6DSOX_STATUS_REG] = 0x03;
    put16(0x22, 1000); put16(0x24, -1000); put16(0x26, 0);  /* gyro */
    put16(0x28, 0); put16(0x2A, 0); put16(0x2C, 2049);     /* accel: about 1 g on z */
    CHECK(ira_lsm6dsox_read(&bus, &r));
    CHECK(fabsf(r.az - 1.0f) < 0.001f && r.ax == 0.0f);
    CHECK(fabsf(r.gx - 70.0f) < 0.01f && fabsf(r.gy + 70.0f) < 0.01f);
    put16(0x28, -32768);
    CHECK(ira_lsm6dsox_read(&bus, &r) && fabsf(r.ax + 15.99f) < 0.01f); /* full scale is +-16 g */

    ira_rate_meter_t m; ira_rate_init(&m);
    for (int i = 0; i < 3000; i++) ira_rate_add(&m, (int64_t)i * 20);   /* 60 s at 50 Hz */
    CHECK(fabsf(ira_rate_hz(&m) - 50.0f) < 0.01f && m.gaps_over_40ms == 0 && m.max_gap_ms == 20);
    ira_rate_add(&m, 59980 + 100);
    CHECK(m.gaps_over_40ms == 1 && m.max_gap_ms == 100);
    CHECK_DONE("test_imu");
}
