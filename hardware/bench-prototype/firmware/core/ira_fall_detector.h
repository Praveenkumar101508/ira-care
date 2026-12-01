/* The watch's fall detection, ported line for line from Kotlin for the bench prototype:
 *   FallDetector.kt            the rule detector (impact, then stillness), the carer's settings;
 *   FallModel.kt SampleWindow  the last 4 s resampled to 50 Hz (latest sample per 20 ms slot);
 *   RecoveringFallDetector.kt  model v3 in "recover" mode (candidate 1.6 g, threshold 0.9, D-115).
 * No threshold, timing or countdown is changed here: the countdown itself is the server's
 * (POST /devices/me/fall opens an asking alert with the server's own deadline). */
#ifndef IRA_FALL_DETECTOR_H
#define IRA_FALL_DETECTOR_H

#include <stdbool.h>
#include <stdint.h>

#include "ira_fall_model.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int64_t at_ms;
    float x, y, z; /* g */
} ira_sample_t;

float ira_magnitude_g(const ira_sample_t *s);

/* FallSettings.kt defaults: 2.5 g, 20 s still, 0.3 g, 3 moving samples tolerated. */
typedef struct {
    float impact_g;
    int still_seconds;
    float still_threshold_g;
    int moving_samples_tolerated;
} ira_fall_settings_t;

ira_fall_settings_t ira_fall_settings_default(void);

typedef enum { IRA_EV_NONE = 0, IRA_EV_IMPACT_SEEN, IRA_EV_CLEARED, IRA_EV_SUSPECTED_FALL } ira_event_kind_t;

typedef struct {
    ira_event_kind_t kind;
    int64_t at_ms;       /* impact time for a suspected fall; the sample's time otherwise */
    float peak_g;
    int still_seconds;   /* 20 from the rules, 0 from the model */
} ira_fall_event_t;

/* On-wrist state, as on the watch: unknown counts as worn. */
typedef enum { IRA_WRIST_UNKNOWN = 0, IRA_WRIST_ON, IRA_WRIST_OFF } ira_wrist_t;

typedef struct {
    ira_fall_settings_t settings;
    int64_t impact_at;
    float peak;
    int moving_samples;
    ira_wrist_t wrist;
} ira_rule_detector_t;

void ira_rule_init(ira_rule_detector_t *d, ira_fall_settings_t settings);
void ira_rule_reset(ira_rule_detector_t *d);
ira_fall_event_t ira_rule_feed(ira_rule_detector_t *d, const ira_sample_t *s);

typedef struct {
    float rows[IRA_FALL_WINDOW][4];
    int start, count;   /* ring */
    int64_t last_slot;
} ira_sample_window_t;

void ira_window_init(ira_sample_window_t *w);
void ira_window_add(ira_sample_window_t *w, const ira_sample_t *s);
bool ira_window_full(const ira_sample_window_t *w);
void ira_window_snapshot(const ira_sample_window_t *w, float out[IRA_FALL_WINDOW][4]);

/* The model call, replaceable in tests. Returns a probability, or a negative number when the
 * model is unavailable (then, as on the watch, only the rules run). */
typedef float (*ira_inference_fn)(const float window[IRA_FALL_WINDOW][4]);

typedef struct {
    ira_rule_detector_t rules;
    ira_sample_window_t window;
    ira_inference_fn inference;
    float threshold, candidate_g;
    int64_t candidate_at, peak_at;
    float peak_g;
    float last_probability; /* negative until the model has scored a candidate */
} ira_recovering_detector_t;

#define IRA_SETTLE_MS 1500
#define IRA_AFTER_PEAK_MS 2000

void ira_recovering_init(ira_recovering_detector_t *d, ira_fall_settings_t settings, ira_inference_fn inference);
ira_fall_event_t ira_recovering_feed(ira_recovering_detector_t *d, const ira_sample_t *s);
void ira_recovering_set_wrist(ira_recovering_detector_t *d, ira_wrist_t wrist);

#ifdef __cplusplus
}
#endif
#endif
