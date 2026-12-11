/* The MAX32664 hub driver on a scripted bus, and the heart-rate parser on recorded-shape frames.
 * SpO2 bytes are present in every frame and must leave no trace. */
#include <string.h>

#include "check.h"
#include "ira_ppg_max32664.h"

/* ---- a scripted hub: records the writes, answers the reads in order ---- */
typedef struct {
    uint8_t written[64][8];
    size_t wlen[64];
    int nw;
    const uint8_t *const *answers;
    const size_t *alen;
    int na, next;
    int delays;
} hub_t;
static int hw(void *ctx, const uint8_t *d, size_t n) {
    hub_t *h = ctx;
    if (h->nw >= 64 || n > 8) return -1;
    memcpy(h->written[h->nw], d, n); h->wlen[h->nw++] = n;
    return 0;
}
static int hr(void *ctx, uint8_t *d, size_t n) {
    hub_t *h = ctx;
    if (h->next >= h->na) return -1;
    const size_t have = h->alen[h->next];
    memset(d, 0xee, n);
    memcpy(d, h->answers[h->next++], have < n ? have : n);
    return 0;
}
static void hd(void *ctx, int ms) { (void)ms; ((hub_t *)ctx)->delays++; }

static bool wrote(const hub_t *h, int i, const uint8_t *bytes, size_t n) {
    return i < h->nw && h->wlen[i] == n && memcmp(h->written[i], bytes, n) == 0;
}

int main(void) {
    /* ---- the parser: HR, confidence and status come out; SpO2 does not exist ---- */
    ira_hr_reading_t r;
    const uint8_t frame[6] = {0x02, 0xd0, 95, 0x03, 0xd4, 3};   /* 72.0 bpm, 95 %, SpO2 98.0 %, finger */
    CHECK(ira_ppg_parse(frame, 6, &r));
    CHECK(r.bpm > 71.99f && r.bpm < 72.01f && r.confidence == 95 && r.contact);
    CHECK(ira_hr_usable(&r));
    /* the same frame with other SpO2 bytes gives the same reading: nothing of them is read */
    ira_hr_reading_t r2;
    const uint8_t frame2[6] = {0x02, 0xd0, 95, 0x00, 0x00, 3};
    CHECK(ira_ppg_parse(frame2, 6, &r2) && memcmp(&r, &r2, sizeof r) == 0);
    const uint8_t frame3[6] = {0x02, 0xd0, 95, 0xff, 0xff, 3};
    CHECK(ira_ppg_parse(frame3, 6, &r2) && memcmp(&r, &r2, sizeof r) == 0);
    CHECK(sizeof(ira_hr_reading_t) <= 8);   /* bpm, confidence, contact: no room for an SpO2 field */
    /* unusable readings: no contact, low confidence, impossible rates */
    const uint8_t off_wrist[6] = {0x02, 0xd0, 95, 0x03, 0xd4, 0};
    CHECK(ira_ppg_parse(off_wrist, 6, &r2) && !r2.contact && !ira_hr_usable(&r2));
    const uint8_t unsure[6] = {0x02, 0xd0, 20, 0x03, 0xd4, 3};
    CHECK(ira_ppg_parse(unsure, 6, &r2) && !ira_hr_usable(&r2));
    const uint8_t zero[6] = {0, 0, 100, 0, 0, 3};
    CHECK(ira_ppg_parse(zero, 6, &r2) && !ira_hr_usable(&r2));
    const uint8_t racing[6] = {0x09, 0xc4, 100, 0, 0, 3};   /* 250.0 */
    CHECK(ira_ppg_parse(racing, 6, &r2) && !ira_hr_usable(&r2));
    CHECK(!ira_ppg_parse(frame, 5, &r2));   /* short frame */

    /* ---- the report body: the watch's shape, heart_rate only ---- */
    char body[200];
    CHECK(ira_hr_report_body(body, sizeof body, r.bpm, "2026-12-11T14:05:09+00:00"));
    CHECK(strcmp(body, "{\"readings\":[{\"kind\":\"heart_rate\",\"value\":72.0,\"recorded_at\":\"2026-12-11T14:05:09+00:00\",\"unit\":\"bpm\"}]}") == 0);
    CHECK(strstr(body, "spo2") == NULL && strstr(body, "SpO2") == NULL && strstr(body, "oxygen") == NULL);
    CHECK(!ira_hr_report_body(body, 40, r.bpm, "2026-12-11T14:05:09+00:00"));
    CHECK(!ira_hr_report_body(body, sizeof body, r.bpm, "2026\"x"));

    /* ---- the modem's clock as ISO 8601 ---- */
    char iso[32];
    CHECK(ira_cclk_to_iso("+CCLK: \"26/12/11,14:05:09+00\"", iso) && strcmp(iso, "2026-12-11T14:05:09+00:00") == 0);
    CHECK(ira_cclk_to_iso("+CCLK: \"26/06/01,09:30:00+04\"", iso) && strcmp(iso, "2026-06-01T09:30:00+01:00") == 0);
    CHECK(ira_cclk_to_iso("+CCLK: \"26/06/01,09:30:00-20\"", iso) && strcmp(iso, "2026-06-01T09:30:00-05:00") == 0);
    CHECK(!ira_cclk_to_iso("+CCLK: \"26/13/01,09:30:00+00\"", iso));
    CHECK(!ira_cclk_to_iso("ERROR", iso));
    CHECK(!ira_cclk_to_iso("+CCLK: \"26/06/01\"", iso));

    /* ---- the driver: the hub's command sequence, with SpO2 never asked for ---- */
    static const uint8_t ok[] = {0x00};
    static const uint8_t mode_app[] = {0x00, 0x00};
    static const uint8_t *const begin_answers[] = {mode_app, ok, ok, ok, ok, ok};
    static const size_t begin_len[] = {2, 1, 1, 1, 1, 1};
    hub_t h = {.answers = begin_answers, .alen = begin_len, .na = 6};
    ira_hub_bus_t bus = {hw, hr, hd, &h};
    CHECK(ira_max32664_begin(&bus));
    CHECK(h.nw == 6);
    CHECK(wrote(&h, 0, (const uint8_t[]){0x02, 0x00}, 2));              /* device mode */
    CHECK(wrote(&h, 1, (const uint8_t[]){0x10, 0x00, 0x02}, 3));        /* algorithm output only */
    CHECK(wrote(&h, 2, (const uint8_t[]){0x10, 0x01, 0x01}, 3));        /* FIFO threshold */
    CHECK(wrote(&h, 3, (const uint8_t[]){0x52, 0x00, 0x01}, 3));        /* AGC */
    CHECK(wrote(&h, 4, (const uint8_t[]){0x44, 0x03, 0x01}, 3));        /* MAX30101 on */
    CHECK(wrote(&h, 5, (const uint8_t[]){0x52, 0x02, 0x01}, 3));        /* WHRM mode 1: heart rate */
    CHECK(h.delays == 6);
    /* the hub in bootloader mode: refused */
    static const uint8_t mode_boot[] = {0x00, 0x08};
    static const uint8_t *const boot_answers[] = {mode_boot};
    static const size_t boot_len[] = {2};
    hub_t hb = {.answers = boot_answers, .alen = boot_len, .na = 1};
    ira_hub_bus_t busb = {hw, hr, hd, &hb};
    CHECK(!ira_max32664_begin(&busb));
    /* a command the hub refuses (status 0xFF): begin fails */
    static const uint8_t refused[] = {0xff};
    static const uint8_t *const refuse_answers[] = {mode_app, ok, refused};
    static const size_t refuse_len[] = {2, 1, 1};
    hub_t hrf = {.answers = refuse_answers, .alen = refuse_len, .na = 3};
    ira_hub_bus_t busr = {hw, hr, hd, &hrf};
    CHECK(!ira_max32664_begin(&busr));

    /* reading: one sample waiting, then the report */
    static const uint8_t one[] = {0x00, 0x01};
    static const uint8_t report[] = {0x00, 0x02, 0xd0, 95, 0x03, 0xd4, 3};
    static const uint8_t *const read_answers[] = {one, report};
    static const size_t read_len[] = {2, 7};
    hub_t hr1 = {.answers = read_answers, .alen = read_len, .na = 2};
    ira_hub_bus_t bus1 = {hw, hr, hd, &hr1};
    CHECK(ira_max32664_read(&bus1, &r2));
    CHECK(r2.bpm > 71.99f && r2.bpm < 72.01f && r2.confidence == 95 && r2.contact);
    CHECK(wrote(&hr1, 0, (const uint8_t[]){0x12, 0x00}, 2) && wrote(&hr1, 1, (const uint8_t[]){0x12, 0x01}, 2));
    /* no sample: false and no FIFO read */
    static const uint8_t none[] = {0x00, 0x00};
    static const uint8_t *const empty_answers[] = {none};
    static const size_t empty_len[] = {2};
    hub_t he = {.answers = empty_answers, .alen = empty_len, .na = 1};
    ira_hub_bus_t buse = {hw, hr, hd, &he};
    CHECK(!ira_max32664_read(&buse, &r2) && he.nw == 1);
    /* a bus error */
    hub_t hx = {.answers = empty_answers, .alen = empty_len, .na = 0};
    ira_hub_bus_t busx = {hw, hr, hd, &hx};
    CHECK(!ira_max32664_read(&busx, &r2));
    CHECK_DONE("test_ppg");
}
