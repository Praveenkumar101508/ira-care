/* Heart rate from the MAX30101 optical sensor through the MAX32664 sensor hub (the hub runs Maxim's
 * algorithm; the ESP32-S3 only talks to the hub). In IRA CARE this sensor is used for heart rate only:
 * the hub's report also carries an SpO2 estimate, and those bytes are never parsed, kept or sent
 * (docs/hardware/MCU_ROUTE.md; D-142 keeps SpO2 out of the device route).
 *
 * The hub protocol follows Maxim's "MAX32664 User Guide" (family byte, index byte, data; the hub
 * answers a status byte then data after a short delay). The command values are written as that guide
 * gives them and are marked BENCH-CHECK until the first run on the part, as the other drivers are.
 * The hub's reset/MFIO pins, which put it into application mode at boot, are board code (main.c).
 *
 * The bus is three callbacks, so the same code runs on the board (I2C) and in the host tests. The
 * heart-rate report body matches what the watch sends to POST /devices/me/report (CareApi.kt
 * Reading: kind "heart_rate", value, recorded_at, unit). */
#ifndef IRA_PPG_MAX32664_H
#define IRA_PPG_MAX32664_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define IRA_MAX32664_ADDR 0x55
#define IRA_PATH_REPORT "/api/v1/care/devices/me/report"
/* The hub's algorithm report in output mode 2 (algorithm data only): 6 bytes. */
#define IRA_HUB_REPORT_LEN 6

typedef struct {
    int (*write)(void *ctx, const uint8_t *data, size_t len); /* raw I2C write to the hub; 0 on success */
    int (*read)(void *ctx, uint8_t *data, size_t len);        /* raw I2C read from the hub; 0 on success */
    void (*delay_ms)(void *ctx, int ms);
    void *ctx;
} ira_hub_bus_t;

typedef struct {
    float bpm;          /* 0.1 bpm steps as the hub gives them */
    uint8_t confidence; /* 0..100 */
    bool contact;       /* the hub's status says a wrist (or finger) is on the sensor */
} ira_hr_reading_t;

/* Puts the hub (already in application mode) into heart-rate reporting: algorithm output only, FIFO
 * threshold 1, AGC on, MAX30101 on, WHRM algorithm mode 1. False if a command fails. */
bool ira_max32664_begin(const ira_hub_bus_t *bus);
/* Reads one algorithm report if the hub holds a sample: true and a reading when it does. */
bool ira_max32664_read(const ira_hub_bus_t *bus, ira_hr_reading_t *out);

/* The hub's 6-byte report: HR MSB, HR LSB (x0.1 bpm), confidence, SpO2 MSB, SpO2 LSB, status.
 * Bytes 3 and 4 are skipped: no SpO2 value exists after this call. False when the frame is short. */
bool ira_ppg_parse(const uint8_t *frame, size_t len, ira_hr_reading_t *out);
/* A reading the device sends: contact, confidence at least IRA_HR_MIN_CONFIDENCE, a plausible rate. */
#define IRA_HR_MIN_CONFIDENCE 50
#define IRA_HR_MIN_BPM 30.0f
#define IRA_HR_MAX_BPM 220.0f
bool ira_hr_usable(const ira_hr_reading_t *r);

/* {"readings":[{"kind":"heart_rate","value":72.0,"recorded_at":"<ISO 8601>","unit":"bpm"}]}
 * recorded_at is the ISO time from ira_cclk_to_iso. False if the body does not fit. */
bool ira_hr_report_body(char *out, size_t cap, float bpm, const char *recorded_at_iso);

/* The modem's clock, +CCLK: "yy/MM/dd,hh:mm:ss+zz" (zz in quarter hours), as ISO 8601 with its
 * offset: 2026-12-11T14:05:09+00:00. False when the line is not that shape. */
bool ira_cclk_to_iso(const char *cclk, char out[32]);

#ifdef __cplusplus
}
#endif
#endif
