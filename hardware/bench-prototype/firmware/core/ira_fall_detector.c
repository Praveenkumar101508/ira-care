#include "ira_fall_detector.h"

#include <math.h>
#include <string.h>

float ira_magnitude_g(const ira_sample_t *s) { return sqrtf(s->x * s->x + s->y * s->y + s->z * s->z); }

ira_fall_settings_t ira_fall_settings_default(void) {
    ira_fall_settings_t s = {2.5f, 20, 0.3f, 3};
    return s;
}

static ira_fall_event_t none(void) {
    ira_fall_event_t e = {IRA_EV_NONE, 0, 0.0f, 0};
    return e;
}

/* ---- FallDetector.kt ------------------------------------------------------------------------- */

void ira_rule_init(ira_rule_detector_t *d, ira_fall_settings_t settings) {
    d->settings = settings;
    d->wrist = IRA_WRIST_UNKNOWN;
    ira_rule_reset(d);
}

void ira_rule_reset(ira_rule_detector_t *d) {
    d->impact_at = -1;
    d->peak = 0.0f;
    d->moving_samples = 0;
}

ira_fall_event_t ira_rule_feed(ira_rule_detector_t *d, const ira_sample_t *s) {
    ira_fall_event_t e = none();
    if (d->wrist == IRA_WRIST_OFF) { ira_rule_reset(d); return e; }
    const float g = ira_magnitude_g(s);
    if (d->impact_at < 0) {
        if (g >= d->settings.impact_g) {
            d->impact_at = s->at_ms; d->peak = g; d->moving_samples = 0;
            e.kind = IRA_EV_IMPACT_SEEN; e.at_ms = s->at_ms; e.peak_g = g;
        }
        return e;
    }
    const int64_t since = s->at_ms - d->impact_at;
    if (since <= IRA_SETTLE_MS) {
        if (g > d->peak) d->peak = g;
        return e;
    }
    if (fabsf(g - 1.0f) > d->settings.still_threshold_g) {
        d->moving_samples++;
        if (d->moving_samples > d->settings.moving_samples_tolerated) {
            ira_rule_reset(d);
            e.kind = IRA_EV_CLEARED; e.at_ms = s->at_ms;
            return e;
        }
    }
    if (since >= (int64_t)d->settings.still_seconds * 1000) {
        e.kind = IRA_EV_SUSPECTED_FALL; e.at_ms = d->impact_at; e.peak_g = d->peak;
        e.still_seconds = d->settings.still_seconds;
        ira_rule_reset(d);
    }
    return e;
}

/* ---- FallModel.kt SampleWindow ---------------------------------------------------------------- */

void ira_window_init(ira_sample_window_t *w) {
    memset(w, 0, sizeof *w);
    w->last_slot = INT64_MIN;
}

void ira_window_add(ira_sample_window_t *w, const ira_sample_t *s) {
    const int64_t slot = s->at_ms / (1000 / IRA_FALL_RATE_HZ);
    const float row[4] = {s->x, s->y, s->z, ira_magnitude_g(s)};
    int at;
    if (slot == w->last_slot && w->count > 0) {
        at = (w->start + w->count - 1) % IRA_FALL_WINDOW;          /* replace the latest */
    } else {
        if (w->count == IRA_FALL_WINDOW) { w->start = (w->start + 1) % IRA_FALL_WINDOW; w->count--; }
        at = (w->start + w->count) % IRA_FALL_WINDOW;
        w->count++;
        w->last_slot = slot;
    }
    memcpy(w->rows[at], row, sizeof row);
}

bool ira_window_full(const ira_sample_window_t *w) { return w->count >= IRA_FALL_WINDOW; }

void ira_window_snapshot(const ira_sample_window_t *w, float out[IRA_FALL_WINDOW][4]) {
    for (int i = 0; i < w->count; i++) memcpy(out[i], w->rows[(w->start + i) % IRA_FALL_WINDOW], sizeof out[i]);
}

/* ---- RecoveringFallDetector.kt ---------------------------------------------------------------- */

void ira_recovering_init(ira_recovering_detector_t *d, ira_fall_settings_t settings, ira_inference_fn inference) {
    ira_rule_init(&d->rules, settings);
    ira_window_init(&d->window);
    d->inference = inference;
    d->threshold = ira_fall_threshold();
    d->candidate_g = ira_fall_candidate_g();
    d->candidate_at = -1;
    d->peak_at = -1;
    d->peak_g = 0.0f;
    d->last_probability = -1.0f;
}

void ira_recovering_set_wrist(ira_recovering_detector_t *d, ira_wrist_t wrist) { d->rules.wrist = wrist; }

ira_fall_event_t ira_recovering_feed(ira_recovering_detector_t *d, const ira_sample_t *s) {
    static float snap[IRA_FALL_WINDOW][4];
    ira_window_add(&d->window, s);
    const ira_fall_event_t rule_event = ira_rule_feed(&d->rules, s);
    if (d->rules.wrist == IRA_WRIST_OFF) { d->candidate_at = -1; return none(); }
    if (rule_event.kind == IRA_EV_SUSPECTED_FALL) { d->candidate_at = -1; return rule_event; }

    const float g = ira_magnitude_g(s);
    const int64_t t = s->at_ms;
    if (d->candidate_at < 0) {
        if (g >= d->candidate_g) { d->candidate_at = t; d->peak_at = t; d->peak_g = g; }
        return rule_event;
    }
    if (t - d->candidate_at <= IRA_SETTLE_MS) {
        if (g > d->peak_g) { d->peak_g = g; d->peak_at = t; }
        return rule_event;
    }
    if (t - d->peak_at >= IRA_AFTER_PEAK_MS && ira_window_full(&d->window)) {
        d->candidate_at = -1;
        float p = -1.0f;
        if (d->inference) {
            ira_window_snapshot(&d->window, snap);
            p = d->inference((const float (*)[4])snap);
        }
        d->last_probability = p;
        if (p >= 0.0f && p >= d->threshold) {
            ira_rule_reset(&d->rules);
            ira_fall_event_t e = {IRA_EV_SUSPECTED_FALL, d->peak_at, d->peak_g, 0};
            return e;
        }
    }
    return rule_event;
}
