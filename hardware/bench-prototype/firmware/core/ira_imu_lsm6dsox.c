#include "ira_imu_lsm6dsox.h"

#include <string.h>

bool ira_lsm6dsox_init(const ira_i2c_t *bus) {
    uint8_t who = 0;
    if (bus->read(bus->ctx, bus->addr, LSM6DSOX_WHO_AM_I, &who, 1) || who != LSM6DSOX_WHO_AM_I_VALUE) return false;
    return bus->write(bus->ctx, bus->addr, LSM6DSOX_CTRL3_C, LSM6DSOX_CTRL3_C_BDU_IF_INC) == 0 &&
           bus->write(bus->ctx, bus->addr, LSM6DSOX_CTRL1_XL, LSM6DSOX_CTRL1_XL_104HZ_16G) == 0 &&
           bus->write(bus->ctx, bus->addr, LSM6DSOX_CTRL2_G, LSM6DSOX_CTRL2_G_104HZ_2000DPS) == 0;
}

static int16_t le16(const uint8_t *p) { return (int16_t)(uint16_t)(p[0] | (p[1] << 8)); }

bool ira_lsm6dsox_read(const ira_i2c_t *bus, ira_imu_reading_t *out) {
    uint8_t status = 0;
    if (bus->read(bus->ctx, bus->addr, LSM6DSOX_STATUS_REG, &status, 1) || !(status & 0x01)) return false;
    uint8_t raw[12];
    if (bus->read(bus->ctx, bus->addr, LSM6DSOX_OUTX_L_G, raw, 12)) return false;
    out->gx = le16(raw + 0) * LSM6DSOX_DPS_PER_LSB;
    out->gy = le16(raw + 2) * LSM6DSOX_DPS_PER_LSB;
    out->gz = le16(raw + 4) * LSM6DSOX_DPS_PER_LSB;
    out->ax = le16(raw + 6) * LSM6DSOX_G_PER_LSB;
    out->ay = le16(raw + 8) * LSM6DSOX_G_PER_LSB;
    out->az = le16(raw + 10) * LSM6DSOX_G_PER_LSB;
    return true;
}

void ira_rate_init(ira_rate_meter_t *m) { memset(m, 0, sizeof *m); }

void ira_rate_add(ira_rate_meter_t *m, int64_t at_ms) {
    if (m->samples == 0) m->first_ms = at_ms;
    else {
        const int64_t gap = at_ms - m->last_ms;
        if (gap > m->max_gap_ms) m->max_gap_ms = gap;
        if (gap > 40) m->gaps_over_40ms++;
    }
    m->last_ms = at_ms;
    m->samples++;
}

float ira_rate_hz(const ira_rate_meter_t *m) {
    if (m->samples < 2 || m->last_ms <= m->first_ms) return 0.0f;
    return (float)(m->samples - 1) * 1000.0f / (float)(m->last_ms - m->first_ms);
}
