/* The device end to end on the host: synthetic IMU samples at 104 Hz through the real model and
 * detection, alerts through the outbox to a fake server. Synthetic signals only. */
#include <math.h>
#include <string.h>

#include "check.h"
#include "ira_device.h"
#include "ira_fall_model.h"

static char paths[16][64], bodies[16][IRA_BODY_MAX], keys[16][IRA_KEY_MAX];
static int posts, fail_next;
static int post(void *ctx, const char *path, const char *key, const char *body) {
    (void)ctx;
    if (fail_next > 0) { fail_next--; return 0; }   /* no network */
    snprintf(paths[posts], 64, "%s", path); snprintf(bodies[posts], IRA_BODY_MAX, "%s", body);
    snprintf(keys[posts], IRA_KEY_MAX, "%s", key);
    posts++;
    return 201;
}
static int streamed, buzzes[4];
static void stream(void *ctx, int64_t t, const ira_imu_reading_t *r) { (void)ctx; (void)t; (void)r; streamed++; }
static void buzz(void *ctx, int p) { (void)ctx; buzzes[p]++; }

static void feed(ira_device_t *d, int64_t *t, int n, float az, float ax) {
    for (int i = 0; i < n; i++) {
        ira_imu_reading_t r = {ax, 0, az, 0, 0, 0};
        ira_device_sample(d, *t, &r);
        *t += 1000 / 104 + ((i % 8) == 0);   /* about 104 Hz */
        ira_device_tick(d, *t);
    }
}

int main(void) {
    ira_device_config_t cfg = {post, NULL, buzz, stream, NULL, "bench01", 4};
    ira_device_t d;
    ira_device_init(&d, &cfg, ira_fall_probability);
    int64_t t = 0;

    /* A hard fall with the wearer still afterwards: the rules raise it after 20 s (the backstop). */
    feed(&d, &t, 104 * 5, 1.0f, 0.0f);                  /* standing still */
    feed(&d, &t, 26, 0.3f, 0.0f);                       /* a quarter second near free fall */
    feed(&d, &t, 3, 1.0f, 4.0f);                        /* the impact */
    feed(&d, &t, 104 * 25, 1.0f, 0.0f);                 /* lying still */
    CHECK_MSG(posts >= 1, "posts %d", posts);
    CHECK(strcmp(paths[0], IRA_PATH_FALL) == 0);
    CHECK(strstr(bodies[0], "\"incident_id\":\"bench01-4-i1\"") != NULL && strstr(bodies[0], "\"detection\":1") != NULL);
    CHECK(buzzes[1] >= 1);
    /* The 50 Hz stream: one row per 20 ms slot from a 104 Hz sensor. */
    CHECK_MSG(fabsf(ira_rate_hz(&d.rate) - 50.0f) < 0.5f, "%.2f Hz", ira_rate_hz(&d.rate));
    CHECK(d.rate.gaps_over_40ms == 0);

    /* A short press during the incident: "I'm OK". */
    const int before = posts;
    ira_device_button(&d, t, true); ira_device_button(&d, t + 300, false);
    ira_device_tick(&d, t + 400);
    CHECK(posts == before + 1 && strcmp(paths[before], IRA_PATH_FALL_OK) == 0 && buzzes[3] == 1);

    /* A short press with no incident does nothing; a long press asks for help, delivered once the
     * network is back, with the same key on every attempt. */
    t += 200000;
    ira_device_button(&d, t, true); ira_device_button(&d, t + 200, false);
    ira_device_tick(&d, t + 300);
    CHECK(posts == before + 1);
    fail_next = 2;
    ira_device_button(&d, t + 1000, true); ira_device_button(&d, t + 3500, false);
    ira_device_tick(&d, t + 3600);                       /* fails: waits 5 s */
    ira_device_tick(&d, t + 8600);                       /* fails: waits 10 s */
    CHECK(posts == before + 1);
    ira_device_tick(&d, t + 18600);
    CHECK(posts == before + 2 && strcmp(paths[before + 1], IRA_PATH_HELP) == 0);
    CHECK(strcmp(bodies[before + 1], "{\"via\":\"button\",\"note\":\"\"}") == 0);
    CHECK_DONE("test_device");
}
