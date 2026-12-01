/* ST LSM6DSOX 6-axis IMU over I2C (datasheet DS12814): accelerometer at 104 Hz, +-16 g, and
 * gyroscope at 104 Hz, +-2000 dps. 104 Hz is the output rate nearest above the model's 50 Hz;
 * the fall window keeps the latest sample per 20 ms slot, as the watch does with its own sensor. */
#ifndef IRA_IMU_LSM6DSOX_H
#define IRA_IMU_LSM6DSOX_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define LSM6DSOX_ADDR_LOW 0x6A
#define LSM6DSOX_ADDR_HIGH 0x6B
#define LSM6DSOX_WHO_AM_I 0x0F
#define LSM6DSOX_WHO_AM_I_VALUE 0x6C
#define LSM6DSOX_CTRL1_XL 0x10
#define LSM6DSOX_CTRL2_G 0x11
#define LSM6DSOX_CTRL3_C 0x12
#define LSM6DSOX_STATUS_REG 0x1E
#define LSM6DSOX_OUTX_L_G 0x22

#define LSM6DSOX_CTRL1_XL_104HZ_16G 0x44 /* ODR_XL 0100 (104 Hz), FS_XL 01 (+-16 g) */
#define LSM6DSOX_CTRL2_G_104HZ_2000DPS 0x4C /* ODR_G 0100 (104 Hz), FS_G 11 (+-2000 dps) */
#define LSM6DSOX_CTRL3_C_BDU_IF_INC 0x44 /* block data update, register auto-increment */
#define LSM6DSOX_G_PER_LSB (0.488f / 1000.0f)   /* +-16 g */
#define LSM6DSOX_DPS_PER_LSB (70.0f / 1000.0f)  /* +-2000 dps */

typedef struct {
    int (*read)(void *ctx, uint8_t addr, uint8_t reg, uint8_t *data, int len);  /* 0 on success */
    int (*write)(void *ctx, uint8_t addr, uint8_t reg, uint8_t value);           /* 0 on success */
    void *ctx;
    uint8_t addr;
} ira_i2c_t;

typedef struct {
    float ax, ay, az; /* g */
    float gx, gy, gz; /* degrees per second */
} ira_imu_reading_t;

/* Checks WHO_AM_I and configures both sensors. False if the chip is absent or a write fails. */
bool ira_lsm6dsox_init(const ira_i2c_t *bus);
/* True and a reading when new accelerometer data is ready; false when none is (or on a bus error). */
bool ira_lsm6dsox_read(const ira_i2c_t *bus, ira_imu_reading_t *out);

/* ---- sampling-rate measurement (the TRL 3 protocol's "data captured at the required rate") ---- */
typedef struct {
    int64_t first_ms, last_ms;
    uint32_t samples;
    int64_t max_gap_ms;
    uint32_t gaps_over_40ms; /* a 50 Hz slot missed */
} ira_rate_meter_t;

void ira_rate_init(ira_rate_meter_t *m);
void ira_rate_add(ira_rate_meter_t *m, int64_t at_ms);
/* Samples per second over the whole span, 0 before two samples. */
float ira_rate_hz(const ira_rate_meter_t *m);

#ifdef __cplusplus
}
#endif
#endif
