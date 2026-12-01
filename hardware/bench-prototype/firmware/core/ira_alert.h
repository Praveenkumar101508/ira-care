/* What the bench prototype sends to the care backend: the same calls, bodies and headers as the
 * watch (watch/app/src/main/java/care/ira/watch/api/CareApi.kt), and the watch's outbox rule for
 * urgent events (outbox/Outbox.kt): each event keeps one idempotency key for every attempt, and a
 * failed attempt waits 5 s, 10 s, 20 s ... up to 5 minutes. */
#ifndef IRA_ALERT_H
#define IRA_ALERT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define IRA_PATH_FALL "/api/v1/care/devices/me/fall"
#define IRA_PATH_FALL_OK "/api/v1/care/devices/me/fall/ok"
#define IRA_PATH_HELP "/api/v1/care/devices/me/help"
#define IRA_TOKEN_HEADER "X-Device-Token"
#define IRA_IDEMPOTENCY_HEADER "X-Idempotency-Key"

#define IRA_BODY_MAX 160
#define IRA_KEY_MAX 48
#define IRA_INCIDENT_MAX 40

typedef enum { IRA_ALERT_FALL = 1, IRA_ALERT_FALL_OK, IRA_ALERT_HELP } ira_alert_kind_t;

typedef struct {
    ira_alert_kind_t kind;
    char path[48];
    char body[IRA_BODY_MAX];
    char key[IRA_KEY_MAX];
    int attempts;
    int64_t next_attempt_ms;
} ira_alert_t;

/* Bodies, as CareApi.kt's FallStart and HelpRequest serialise them. The incident id ties a fall to
 * the "I'm OK" or Help that answers it (D-092). Return false if the body does not fit. */
bool ira_alert_fall(ira_alert_t *a, float peak_g, int still_seconds, const char *incident_id, int detection,
                    const char *key);
bool ira_alert_fall_ok(ira_alert_t *a, const char *key);
bool ira_alert_help(ira_alert_t *a, const char *via, const char *incident_id, const char *key);

/* A key unique to this device and boot: "<device>-<boot>-<sequence>". */
void ira_alert_key(char out[IRA_KEY_MAX], const char *device_id, uint32_t boot, uint32_t sequence);

/* The outcome of one attempt, from the HTTP status (or 0 when nothing came back). */
typedef enum { IRA_SEND_DONE, IRA_SEND_RETRY, IRA_SEND_UNAUTHORISED, IRA_SEND_REFUSED } ira_send_outcome_t;
ira_send_outcome_t ira_send_outcome(int http_status);

/* The outbox: a small queue in RAM, sent in order. */
#define IRA_OUTBOX_SLOTS 8
#define IRA_MAX_BACKOFF_MS (5 * 60 * 1000)

typedef int (*ira_post_fn)(void *ctx, const char *path, const char *key, const char *body); /* HTTP status, 0 if none */

typedef struct {
    ira_alert_t items[IRA_OUTBOX_SLOTS];
    int count;
    bool unauthorised; /* the token was refused: stop until paired again */
} ira_outbox_t;

void ira_outbox_init(ira_outbox_t *o);
/* Queue an alert; an alert whose key is already queued is held once. False when full. */
bool ira_outbox_add(ira_outbox_t *o, const ira_alert_t *a);
/* Try the head of the queue if its wait is over; returns the number of alerts delivered. */
int ira_outbox_drain(ira_outbox_t *o, int64_t now_ms, ira_post_fn post, void *ctx);

/* The same in two steps, for a sender that must not hold a lock while the network call runs:
 * copy the head alert if it is due, send it unlocked, then report the HTTP status (0 for none). */
bool ira_outbox_next(const ira_outbox_t *o, int64_t now_ms, ira_alert_t *out);
/* Returns 1 if the alert was delivered. A key no longer at the head is ignored. */
int ira_outbox_result(ira_outbox_t *o, const char *key, int http_status, int64_t now_ms);

#ifdef __cplusplus
}
#endif
#endif
