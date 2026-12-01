/* The C port of the watch's fall detection, on the same synthetic scenarios as the Kotlin tests
 * (FallDetectorTest.kt, RecoveringFallDetectorTest.kt), with a fake model as they use. Synthetic
 * signals only: they say nothing about real falls. */
#include <math.h>
#include <string.h>

#include "check.h"
#include "ira_fall_detector.h"

#define HZ 50
#define MAXN 8000

static ira_sample_t buf[MAXN];
static int n;
static uint32_t rng = 20261126u;

static double rnd(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return (rng & 0xFFFFFF) / 16777216.0; }
static void g(int t, double mag) { buf[n].at_ms = (int64_t)t * 1000 / HZ; buf[n].x = 0; buf[n].y = 0; buf[n].z = (float)mag; n++; }
static void still(int from, int seconds, double noise) { for (int i = 0; i < seconds * HZ; i++) g(from + i, 1.0 + (rnd() - 0.5) * 2 * noise); }
static void moving(int from, int seconds) { for (int i = 0; i < seconds * HZ; i++) g(from + i, i % 10 < 5 ? 1.6 : 0.5); }

/* RecoveringFallDetectorTest.impact: five quiet seconds, a short free fall, an impact, then after. */
static void impact(double peak, int after_moving) {
    n = 0; still(0, 5, 0.05);
    int t = n;
    for (int i = 0; i < HZ / 4; i++) g(t++, 0.3);
    g(t++, peak * 0.8); g(t++, peak); g(t++, 1.6); g(t++, 1.2);
    if (after_moving) moving(t, 25); else still(t, 25, 0.05);
}

/* FallDetectorTest.fall: free fall, impact, bounce, settling, then still for still_s seconds. */
static void fall(double peak, int still_s) {
    n = 0; still(0, 2, 0.05);
    int t = n;
    for (int i = 0; i < HZ / 4; i++) g(t++, 0.3);
    g(t++, peak); g(t++, peak * 0.6); g(t++, 1.8); g(t++, 1.3);
    for (int i = 0; i < HZ / 2; i++) g(t++, 1.0 + (rnd() - 0.5) * 0.3);
    still(t, still_s, 0.05);
}

static void sit_hard(double peak) {
    n = 0; still(0, 2, 0.05);
    int t = n;
    g(t++, peak); g(t++, 1.4);
    for (int i = 0; i < 25 * HZ; i++) g(t++, 1.0 + 0.45 * sin(i / 7.0) * (i % 150 < 40 ? 1.0 : 0.2));
}

static void table_drop(double peak) {
    n = 0; still(0, 1, 0.05);
    int t = n;
    for (int i = 0; i < HZ / 3; i++) g(t++, 0.1);
    g(t++, peak); g(t++, 2.0);
    still(t, 25, 0.01);
}

typedef struct { int falls, impacts, cleared, last_still; float last_peak; } tally_t;

static tally_t run_rules(ira_fall_settings_t s, ira_wrist_t wrist) {
    ira_rule_detector_t d; ira_rule_init(&d, s); d.wrist = wrist;
    tally_t r = {0};
    for (int i = 0; i < n; i++) {
        ira_fall_event_t e = ira_rule_feed(&d, &buf[i]);
        if (e.kind == IRA_EV_IMPACT_SEEN) r.impacts++;
        if (e.kind == IRA_EV_CLEARED) r.cleared++;
        if (e.kind == IRA_EV_SUSPECTED_FALL) { r.falls++; r.last_still = e.still_seconds; r.last_peak = e.peak_g; }
    }
    return r;
}

static float fake_p;
static int asked;
static float peak_index_seen;
static float fake_model(const float w[IRA_FALL_WINDOW][4]) {
    asked++;
    int best = 0;
    for (int i = 1; i < IRA_FALL_WINDOW; i++) if (w[i][3] > w[best][3]) best = i;
    peak_index_seen = (float)best;
    return fake_p;
}

static tally_t run_recover(float p, ira_wrist_t wrist, ira_inference_fn fn, float *last_p) {
    ira_recovering_detector_t d;
    ira_recovering_init(&d, ira_fall_settings_default(), fn);
    d.threshold = 0.95f; d.candidate_g = 2.0f;           /* the Kotlin test's spec */
    ira_recovering_set_wrist(&d, wrist);
    fake_p = p; asked = 0;
    tally_t r = {0};
    for (int i = 0; i < n; i++) {
        ira_fall_event_t e = ira_recovering_feed(&d, &buf[i]);
        if (e.kind == IRA_EV_SUSPECTED_FALL) { r.falls++; r.last_still = e.still_seconds; r.last_peak = e.peak_g; }
    }
    if (last_p) *last_p = d.last_probability;
    return r;
}

static float failing_model(const float w[IRA_FALL_WINDOW][4]) { (void)w; return -1.0f; }

int main(void) {
    ira_fall_settings_t def = ira_fall_settings_default();
    CHECK(def.impact_g == 2.5f && def.still_seconds == 20 && def.still_threshold_g == 0.3f && def.moving_samples_tolerated == 3);

    /* FallDetectorTest */
    fall(3.5, 25);
    tally_t r = run_rules(def, IRA_WRIST_UNKNOWN);
    CHECK(r.impacts == 1 && r.falls == 1 && r.last_still == 20 && r.last_peak >= 3.5f);
    sit_hard(2.8);
    r = run_rules(def, IRA_WRIST_UNKNOWN);
    CHECK(r.impacts >= 1 && r.cleared >= 1 && r.falls == 0);
    table_drop(6.0);
    r = run_rules(def, IRA_WRIST_OFF);
    CHECK(r.impacts == 0 && r.falls == 0);
    ira_fall_settings_t s4 = def; s4.impact_g = 4.0f;
    fall(3.5, 25); CHECK(run_rules(s4, IRA_WRIST_UNKNOWN).falls == 0);
    fall(4.5, 25); CHECK(run_rules(s4, IRA_WRIST_UNKNOWN).falls == 1);
    ira_fall_settings_t s30 = def; s30.still_seconds = 30;
    fall(3.5, 22); CHECK(run_rules(s30, IRA_WRIST_UNKNOWN).falls == 0);

    /* RecoveringFallDetectorTest */
    float lp;
    impact(2.2, 0);
    CHECK(run_rules(def, IRA_WRIST_UNKNOWN).falls == 0);                    /* the rules alone miss it */
    r = run_recover(0.99f, IRA_WRIST_UNKNOWN, fake_model, &lp);
    CHECK(r.falls == 1 && r.last_still == 0 && fabsf(r.last_peak - 2.2f) < 1e-5f && lp == 0.99f);

    impact(3.5, 1);
    CHECK(run_rules(def, IRA_WRIST_UNKNOWN).falls == 0);
    CHECK(run_recover(0.99f, IRA_WRIST_UNKNOWN, fake_model, NULL).falls == 1);  /* raised by the model */

    impact(3.5, 0);
    r = run_recover(0.01f, IRA_WRIST_UNKNOWN, fake_model, NULL);
    CHECK(r.falls == 1 && r.last_still == 20);                                 /* the rules are the backstop */

    impact(3.5, 1);
    CHECK(run_recover(0.5f, IRA_WRIST_UNKNOWN, fake_model, NULL).falls == 0);

    impact(1.8, 0);
    CHECK(run_recover(0.99f, IRA_WRIST_UNKNOWN, fake_model, NULL).falls == 0 && asked == 0);

    impact(3.5, 0);
    CHECK(run_recover(0.99f, IRA_WRIST_OFF, fake_model, NULL).falls == 0);

    impact(2.2, 0);
    r = run_recover(0.0f, IRA_WRIST_UNKNOWN, failing_model, &lp);
    CHECK(r.falls == run_rules(def, IRA_WRIST_UNKNOWN).falls && lp < 0.0f);     /* a failing model is the rules alone */

    impact(2.6, 1);
    run_recover(0.0f, IRA_WRIST_UNKNOWN, fake_model, NULL);
    CHECK_MSG(peak_index_seen >= 97 && peak_index_seen <= 103, "peak at %.0f, expected about 100", peak_index_seen);

    /* The sample window keeps the latest sample per 20 ms slot (a 104 Hz sensor gives 50 Hz rows). */
    ira_sample_window_t w; ira_window_init(&w);
    for (int i = 0; i < 1040; i++) { ira_sample_t s = {(int64_t)i * 1000 / 104, 0, 0, (float)i}; ira_window_add(&w, &s); }
    CHECK(ira_window_full(&w) && w.count == 200);
    static float snap[200][4]; ira_window_snapshot(&w, snap);
    CHECK(snap[199][2] == 1039.0f);
    CHECK_DONE("test_fall_detector");
}
