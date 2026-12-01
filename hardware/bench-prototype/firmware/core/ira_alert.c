#include "ira_alert.h"

#include <stdio.h>
#include <string.h>

static bool safe_text(const char *s) {
    for (; s && *s; s++)
        if (*s == '"' || *s == '\\' || (unsigned char)*s < 0x20) return false;
    return true;
}

static bool finish(ira_alert_t *a, ira_alert_kind_t kind, const char *path, int written, const char *key) {
    if (written < 0 || written >= IRA_BODY_MAX || !key || strlen(key) >= IRA_KEY_MAX || !safe_text(key)) return false;
    a->kind = kind;
    snprintf(a->path, sizeof a->path, "%s", path);
    snprintf(a->key, sizeof a->key, "%s", key);
    a->attempts = 0;
    a->next_attempt_ms = 0;
    return true;
}

bool ira_alert_fall(ira_alert_t *a, float peak_g, int still_seconds, const char *incident_id, int detection,
                    const char *key) {
    if (!incident_id || !safe_text(incident_id) || strlen(incident_id) >= IRA_INCIDENT_MAX) return false;
    const int n = snprintf(a->body, sizeof a->body,
                           "{\"peak_g\":%.2f,\"still_seconds\":%d,\"incident_id\":\"%s\",\"detection\":%d}",
                           (double)peak_g, still_seconds, incident_id, detection);
    return finish(a, IRA_ALERT_FALL, IRA_PATH_FALL, n, key);
}

bool ira_alert_fall_ok(ira_alert_t *a, const char *key) {
    const int n = snprintf(a->body, sizeof a->body, "{}");
    return finish(a, IRA_ALERT_FALL_OK, IRA_PATH_FALL_OK, n, key);
}

bool ira_alert_help(ira_alert_t *a, const char *via, const char *incident_id, const char *key) {
    if (!via || !safe_text(via) || (incident_id && (!safe_text(incident_id) || strlen(incident_id) >= IRA_INCIDENT_MAX)))
        return false;
    const int n = incident_id
        ? snprintf(a->body, sizeof a->body, "{\"via\":\"%s\",\"note\":\"\",\"incident_id\":\"%s\"}", via, incident_id)
        : snprintf(a->body, sizeof a->body, "{\"via\":\"%s\",\"note\":\"\"}", via);
    return finish(a, IRA_ALERT_HELP, IRA_PATH_HELP, n, key);
}

void ira_alert_key(char out[IRA_KEY_MAX], const char *device_id, uint32_t boot, uint32_t sequence) {
    snprintf(out, IRA_KEY_MAX, "%.24s-%lu-%lu", device_id ? device_id : "bench",
             (unsigned long)boot, (unsigned long)sequence);
}

ira_send_outcome_t ira_send_outcome(int status) {
    if (status >= 200 && status < 300) return IRA_SEND_DONE;
    if (status == 401) return IRA_SEND_UNAUTHORISED;
    /* No answer, a timeout, too many requests or a server error: worth trying again. */
    if (status == 0 || status == 408 || status == 429 || status >= 500) return IRA_SEND_RETRY;
    return IRA_SEND_REFUSED; /* a 4xx the server will give again; kept out of the queue */
}

void ira_outbox_init(ira_outbox_t *o) { memset(o, 0, sizeof *o); }

bool ira_outbox_add(ira_outbox_t *o, const ira_alert_t *a) {
    for (int i = 0; i < o->count; i++)
        if (strcmp(o->items[i].key, a->key) == 0) return true;
    if (o->count == IRA_OUTBOX_SLOTS) return false;
    o->items[o->count++] = *a;
    return true;
}

static void pop(ira_outbox_t *o) {
    memmove(&o->items[0], &o->items[1], (size_t)(o->count - 1) * sizeof o->items[0]);
    o->count--;
}

bool ira_outbox_next(const ira_outbox_t *o, int64_t now_ms, ira_alert_t *out) {
    if (o->count == 0 || o->unauthorised || o->items[0].next_attempt_ms > now_ms) return false;
    *out = o->items[0];
    return true;
}

int ira_outbox_result(ira_outbox_t *o, const char *key, int http_status, int64_t now_ms) {
    if (o->count == 0 || strcmp(o->items[0].key, key) != 0) return 0;
    ira_alert_t *a = &o->items[0];
    a->attempts++;
    const ira_send_outcome_t out = ira_send_outcome(http_status);
    if (out == IRA_SEND_DONE) { pop(o); return 1; }
    if (out == IRA_SEND_REFUSED) { pop(o); return 0; }
    if (out == IRA_SEND_UNAUTHORISED) { o->unauthorised = true; return 0; }
    const int shift = a->attempts - 1 < 12 ? a->attempts - 1 : 12;
    int64_t wait = (int64_t)5000 << shift;
    if (wait > IRA_MAX_BACKOFF_MS) wait = IRA_MAX_BACKOFF_MS;
    a->next_attempt_ms = now_ms + wait;
    return 0;
}

int ira_outbox_drain(ira_outbox_t *o, int64_t now_ms, ira_post_fn post, void *ctx) {
    int delivered = 0;
    ira_alert_t a;
    while (ira_outbox_next(o, now_ms, &a)) {
        const int before = o->count;
        delivered += ira_outbox_result(o, a.key, post(ctx, a.path, a.key, a.body), now_ms);
        if (o->count == before) break;   /* not removed: it waits (or the token was refused) */
    }
    return delivered;
}
