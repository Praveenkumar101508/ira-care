/* The synthetic windows of tools/export_fall_model.py (synthetic_window), bit for bit. No dataset
 * sample is used: gravity on one axis, noise, and for odd k an impact at sample 100. */
#ifndef IRA_SYNTHETIC_WINDOWS_H
#define IRA_SYNTHETIC_WINDOWS_H

#include <math.h>
#include <stdint.h>

static uint32_t ira_xorshift32(uint32_t s) {
    s ^= s << 13;
    s ^= s >> 17;
    s ^= s << 5;
    return s;
}

static void ira_synthetic_window(int k, float out[200][4]) {
    uint32_t s = 0x9E3779B9u ^ (uint32_t)((uint32_t)k * 2654435761u);
    if (s == 0) s = 1;
    const int axis = k % 3;
    for (int i = 0; i < 200; i++) {
        int row[3];
        for (int c = 0; c < 3; c++) {
            s = ira_xorshift32(s);
            const int amp = (k % 4 == 3 && i > 110) ? 64 : 12;
            row[c] = (int)(s % (uint32_t)(2 * amp + 1)) - amp;
        }
        row[axis] += 1024;
        if (k % 2 == 1 && i >= 100 && i < 104) {
            s = ira_xorshift32(s);
            row[(axis + 1) % 3] += 1536 + (int)(s % 4609u);
        }
        for (int c = 0; c < 3; c++) out[i][c] = (float)row[c] / 1024.0f;
        const float x = out[i][0], y = out[i][1], z = out[i][2];
        const float xy = x * x + y * y;
        out[i][3] = sqrtf(xy + z * z);
    }
}

#endif
