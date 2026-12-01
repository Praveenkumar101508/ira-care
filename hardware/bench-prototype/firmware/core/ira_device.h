/* The bench prototype's behaviour, independent of the board: samples in, alerts out.
 *
 *   every IMU sample   -> the fall detection (the watch's, unchanged) and the 50 Hz stream;
 *   a suspected fall   -> POST /devices/me/fall (detection 1 opens an incident; later detections
 *                         in the same incident are counted, D-092), and the buzzer;
 *   a short press      -> during an incident: POST /devices/me/fall/ok ("I'm OK");
 *   a long press (2 s) -> POST /devices/me/help (via "button"), tied to the incident if one is open.
 *
 * The countdown is the server's: the fall call opens an asking alert and the server escalates at
 * its own deadline. The device keeps an incident open for IRA_INCIDENT_MS only to tie the button
 * to it; it never decides an escalation itself. */
#ifndef IRA_DEVICE_H
#define IRA_DEVICE_H

#include <stdbool.h>
#include <stdint.h>

#include "ira_alert.h"
#include "ira_fall_detector.h"
#include "ira_imu_lsm6dsox.h"

#ifdef __cplusplus
extern "C" {
#endif

#define IRA_INCIDENT_MS 120000
#define IRA_LONG_PRESS_MS 2000

typedef struct {
    /* Board services (all optional except post). */
    ira_post_fn post;                                    /* sends one alert; HTTP status or 0 */
    void *post_ctx;
    void (*buzz)(void *ctx, int pattern);                /* 1: fall suspected, 2: help sent, 3: I'm OK sent */
    void (*stream)(void *ctx, int64_t at_ms, const ira_imu_reading_t *r); /* one call per 20 ms slot */
    void *board_ctx;
    char device_id[25];
    uint32_t boot;
} ira_device_config_t;

typedef struct {
    ira_device_config_t cfg;
    ira_recovering_detector_t detector;
    ira_outbox_t outbox;
    ira_rate_meter_t rate;
    uint32_t sequence;
    char incident[IRA_INCIDENT_MAX];
    int64_t incident_at;      /* -1 when none */
    int detections;
    int64_t pressed_at;       /* -1 when the button is up */
    int64_t last_stream_slot;
    uint32_t falls_raised;
} ira_device_t;

void ira_device_init(ira_device_t *d, const ira_device_config_t *cfg, ira_inference_fn inference);
void ira_device_sample(ira_device_t *d, int64_t at_ms, const ira_imu_reading_t *r);
void ira_device_button(ira_device_t *d, int64_t at_ms, bool down);
/* Sends what is due; call often (every 100 ms is plenty). Returns alerts delivered. */
int ira_device_tick(ira_device_t *d, int64_t now_ms);

#ifdef __cplusplus
}
#endif
#endif
