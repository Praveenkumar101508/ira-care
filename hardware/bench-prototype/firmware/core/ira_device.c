#include "ira_device.h"

#include <stdio.h>
#include <string.h>

void ira_device_init(ira_device_t *d, const ira_device_config_t *cfg, ira_inference_fn inference) {
    memset(d, 0, sizeof *d);
    d->cfg = *cfg;
    ira_recovering_init(&d->detector, ira_fall_settings_default(), inference);
    ira_outbox_init(&d->outbox);
    ira_rate_init(&d->rate);
    d->incident_at = -1;
    d->pressed_at = -1;
    d->last_stream_slot = -1;
}

static void next_key(ira_device_t *d, char key[IRA_KEY_MAX]) {
    ira_alert_key(key, d->cfg.device_id, d->cfg.boot, ++d->sequence);
}

static bool incident_open(const ira_device_t *d, int64_t now) {
    return d->incident_at >= 0 && now - d->incident_at <= IRA_INCIDENT_MS;
}

static void buzz(ira_device_t *d, int pattern) {
    if (d->cfg.buzz) d->cfg.buzz(d->cfg.board_ctx, pattern);
}

void ira_device_sample(ira_device_t *d, int64_t at_ms, const ira_imu_reading_t *r) {
    const int64_t slot = at_ms / 20;
    if (slot != d->last_stream_slot) {
        d->last_stream_slot = slot;
        ira_rate_add(&d->rate, at_ms);
        if (d->cfg.stream) d->cfg.stream(d->cfg.board_ctx, at_ms, r);
    }
    const ira_sample_t s = {at_ms, r->ax, r->ay, r->az};
    const ira_fall_event_t e = ira_recovering_feed(&d->detector, &s);
    if (e.kind != IRA_EV_SUSPECTED_FALL) return;
    d->falls_raised++;
    if (!incident_open(d, at_ms)) {
        snprintf(d->incident, sizeof d->incident, "%.16s-%lu-i%lu", d->cfg.device_id, (unsigned long)d->cfg.boot,
                 (unsigned long)d->falls_raised);
        d->incident_at = at_ms;
        d->detections = 0;
    }
    d->detections++;
    char key[IRA_KEY_MAX];
    next_key(d, key);
    ira_alert_t a;
    if (ira_alert_fall(&a, e.peak_g, e.still_seconds, d->incident, d->detections, key)) ira_outbox_add(&d->outbox, &a);
    buzz(d, 1);
}

void ira_device_button(ira_device_t *d, int64_t at_ms, bool down) {
    if (down) { if (d->pressed_at < 0) d->pressed_at = at_ms; return; }
    if (d->pressed_at < 0) return;
    const int64_t held = at_ms - d->pressed_at;
    d->pressed_at = -1;
    char key[IRA_KEY_MAX];
    ira_alert_t a;
    const bool open = incident_open(d, at_ms);
    if (held >= IRA_LONG_PRESS_MS) {
        next_key(d, key);
        if (ira_alert_help(&a, open ? "fall" : "button", open ? d->incident : NULL, key)) ira_outbox_add(&d->outbox, &a);
        buzz(d, 2);
    } else if (open) {
        next_key(d, key);
        if (ira_alert_fall_ok(&a, key)) ira_outbox_add(&d->outbox, &a);
        d->incident_at = -1;
        buzz(d, 3);
    }
}

int ira_device_tick(ira_device_t *d, int64_t now_ms) {
    return ira_outbox_drain(&d->outbox, now_ms, d->cfg.post, d->cfg.post_ctx);
}
