#include "ira_ppg_max32664.h"

#include <stdio.h>
#include <string.h>

/* The hub needs a pause between a command and its answer: 2 ms for most, more for enabling the
 * sensor and the algorithm (BENCH-CHECK: the user guide gives up to 45 ms). */
#define HUB_CMD_MS 6
#define HUB_ENABLE_MS 45

/* Writes [family, index, data...] and reads the status byte (0x00 is success). */
static bool hub_command(const ira_hub_bus_t *bus, uint8_t family, uint8_t index, const uint8_t *data, size_t n, int wait_ms) {
    uint8_t cmd[8] = {family, index};
    if (n > sizeof cmd - 2) return false;
    memcpy(cmd + 2, data, n);
    if (bus->write(bus->ctx, cmd, 2 + n)) return false;
    bus->delay_ms(bus->ctx, wait_ms);
    uint8_t status = 0xff;
    if (bus->read(bus->ctx, &status, 1)) return false;
    return status == 0x00;
}

/* Writes [family, index] and reads status + n data bytes. */
static bool hub_query(const ira_hub_bus_t *bus, uint8_t family, uint8_t index, uint8_t *data, size_t n) {
    const uint8_t cmd[2] = {family, index};
    uint8_t buf[1 + IRA_HUB_REPORT_LEN];
    if (n > IRA_HUB_REPORT_LEN) return false;
    if (bus->write(bus->ctx, cmd, 2)) return false;
    bus->delay_ms(bus->ctx, HUB_CMD_MS);
    if (bus->read(bus->ctx, buf, 1 + n)) return false;
    if (buf[0] != 0x00) return false;
    memcpy(data, buf + 1, n);
    return true;
}

bool ira_max32664_begin(const ira_hub_bus_t *bus) {
    uint8_t mode;
    /* 0x02 0x00: read device mode; 0x00 is application mode (the board's reset/MFIO sequence). */
    if (!hub_query(bus, 0x02, 0x00, &mode, 1) || mode != 0x00) return false;
    const uint8_t one = 0x01, two = 0x02;
    return hub_command(bus, 0x10, 0x00, &two, 1, HUB_CMD_MS)      /* output mode: algorithm data only */
        && hub_command(bus, 0x10, 0x01, &one, 1, HUB_CMD_MS)      /* FIFO interrupt threshold 1 */
        && hub_command(bus, 0x52, 0x00, &one, 1, HUB_CMD_MS)      /* automatic gain control on */
        && hub_command(bus, 0x44, 0x03, &one, 1, HUB_ENABLE_MS)   /* MAX30101 on */
        && hub_command(bus, 0x52, 0x02, &one, 1, HUB_ENABLE_MS);  /* WHRM algorithm, mode 1 */
}

bool ira_max32664_read(const ira_hub_bus_t *bus, ira_hr_reading_t *out) {
    uint8_t count;
    if (!hub_query(bus, 0x12, 0x00, &count, 1) || count == 0) return false;   /* samples in the FIFO */
    uint8_t frame[IRA_HUB_REPORT_LEN];
    if (!hub_query(bus, 0x12, 0x01, frame, sizeof frame)) return false;       /* read one report */
    return ira_ppg_parse(frame, sizeof frame, out);
}

bool ira_ppg_parse(const uint8_t *frame, size_t len, ira_hr_reading_t *out) {
    memset(out, 0, sizeof *out);
    if (len < IRA_HUB_REPORT_LEN) return false;
    out->bpm = (float)(((unsigned)frame[0] << 8) | frame[1]) / 10.0f;
    out->confidence = frame[2];
    /* frame[3], frame[4]: the SpO2 estimate. Not read. */
    out->contact = frame[5] == 3;   /* 3: a finger or wrist is on the sensor */
    return true;
}

bool ira_hr_usable(const ira_hr_reading_t *r) {
    return r->contact && r->confidence >= IRA_HR_MIN_CONFIDENCE && r->bpm >= IRA_HR_MIN_BPM && r->bpm <= IRA_HR_MAX_BPM;
}

bool ira_hr_report_body(char *out, size_t cap, float bpm, const char *recorded_at_iso) {
    if (strchr(recorded_at_iso, '"') || strchr(recorded_at_iso, '\\')) return false;
    const int n = snprintf(out, cap, "{\"readings\":[{\"kind\":\"heart_rate\",\"value\":%.1f,\"recorded_at\":\"%s\",\"unit\":\"bpm\"}]}",
                           (double)bpm, recorded_at_iso);
    return n > 0 && (size_t)n < cap;
}

static bool two_digits(const char *p, int *v) {
    if (p[0] < '0' || p[0] > '9' || p[1] < '0' || p[1] > '9') return false;
    *v = (p[0] - '0') * 10 + (p[1] - '0');
    return true;
}

bool ira_cclk_to_iso(const char *cclk, char out[32]) {
    /* +CCLK: "26/12/11,14:05:09+00" */
    const char *q = strchr(cclk, '"');
    if (!q) return false;
    q++;
    int yy, mo, dd, hh, mi, ss, zz;
    if (strlen(q) < 20 || !two_digits(q, &yy) || q[2] != '/' || !two_digits(q + 3, &mo) || q[5] != '/' ||
        !two_digits(q + 6, &dd) || q[8] != ',' || !two_digits(q + 9, &hh) || q[11] != ':' ||
        !two_digits(q + 12, &mi) || q[14] != ':' || !two_digits(q + 15, &ss) || (q[17] != '+' && q[17] != '-') ||
        !two_digits(q + 18, &zz))
        return false;
    if (mo < 1 || mo > 12 || dd < 1 || dd > 31 || hh > 23 || mi > 59 || ss > 59 || zz > 96) return false;
    const int off_min = zz * 15;   /* quarter hours */
    const int n = snprintf(out, 32, "20%02d-%02d-%02dT%02d:%02d:%02d%c%02d:%02d", yy % 100, mo % 100, dd % 100, hh % 100,
                           mi % 100, ss % 100, q[17], (off_min / 60) % 100, off_min % 60);
    return n == 25;
}
