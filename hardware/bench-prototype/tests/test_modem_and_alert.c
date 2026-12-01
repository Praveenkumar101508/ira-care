/* The A76xx AT conversation against a scripted fake module, and the alert bodies and outbox. */
#include <string.h>

#include "check.h"
#include "ira_alert.h"
#include "ira_modem_a76xx.h"

/* ---- a scripted fake modem ---- */
typedef struct {
    char sent[4096];
    size_t sent_len;
    const char *const *replies; /* one reply per read, NULL = timeout */
    int n_replies, next;
} fake_t;

static int fw(void *ctx, const char *d, size_t n) {
    fake_t *f = ctx;
    if (f->sent_len + n >= sizeof f->sent) return -1;
    memcpy(f->sent + f->sent_len, d, n); f->sent_len += n; f->sent[f->sent_len] = 0;
    return 0;
}
static int fr(void *ctx, char *buf, size_t cap, int timeout_ms) {
    (void)timeout_ms;
    fake_t *f = ctx;
    if (f->next >= f->n_replies || !f->replies[f->next]) { f->next++; return -1; }
    snprintf(buf, cap, "%s", f->replies[f->next++]);
    return (int)strlen(buf);
}

static const char *const POST_OK[] = {
    "OK",                         /* HTTPINIT */
    "OK",                         /* URL */
    "OK",                         /* CONTENT */
    "OK",                         /* USERDATA */
    "DOWNLOAD", "OK",             /* HTTPDATA + body */
    "OK", "", "+HTTPACTION: 1,201,57", /* HTTPACTION and its result */
    "OK",                         /* HTTPTERM */
};

/* ---- the outbox's fake server ---- */
static int statuses[16], n_status, calls;
static char last_key[64];
static int post(void *ctx, const char *path, const char *key, const char *body) {
    (void)ctx; (void)path; (void)body;
    snprintf(last_key, sizeof last_key, "%s", key);
    const int i = calls++;
    return i < n_status ? statuses[i] : 201;
}

int main(void) {
    /* A POST, command by command. */
    fake_t f = {.replies = POST_OK, .n_replies = (int)(sizeof POST_OK / sizeof *POST_OK)};
    ira_at_io_t io = {fw, fr, &f};
    int status = -1;
    CHECK(ira_a76xx_post(&io, "https://care.example", "/api/v1/care/devices/me/fall", "tok123", "bench-1-1",
                         "{\"peak_g\":3.10}", &status, NULL, 0) == IRA_MODEM_OK);
    CHECK(status == 201);
    CHECK(strstr(f.sent, "AT+HTTPINIT\r\n") == f.sent);
    CHECK(strstr(f.sent, "AT+HTTPPARA=\"URL\",\"https://care.example/api/v1/care/devices/me/fall\"\r\n") != NULL);
    CHECK(strstr(f.sent, "AT+HTTPPARA=\"CONTENT\",\"application/json\"\r\n") != NULL);
    CHECK(strstr(f.sent, "AT+HTTPPARA=\"USERDATA\",\"X-Device-Token: tok123\\r\\nX-Idempotency-Key: bench-1-1\"\r\n") != NULL);
    CHECK(strstr(f.sent, "AT+HTTPDATA=15,10000\r\n{\"peak_g\":3.10}AT+HTTPACTION=1\r\n") != NULL);
    CHECK(strstr(f.sent, "AT+HTTPTERM\r\n") != NULL);

    /* Plain http and unsafe text are refused before anything is sent. */
    fake_t g = {.replies = POST_OK, .n_replies = 0};
    ira_at_io_t io2 = {fw, fr, &g};
    CHECK(ira_a76xx_post(&io2, "http://care.example", "/x", "t", "k", "{}", &status, NULL, 0) == IRA_MODEM_BAD_INPUT);
    CHECK(ira_a76xx_post(&io2, "https://care.example", "/x", "t\"; AT+X", "k", "{}", &status, NULL, 0) == IRA_MODEM_BAD_INPUT);
    CHECK(g.sent_len == 0);

    /* An ERROR mid-way still closes the session. */
    static const char *const ERR[] = {"OK", "ERROR", "OK"};
    fake_t h = {.replies = ERR, .n_replies = 3};
    ira_at_io_t io3 = {fw, fr, &h};
    CHECK(ira_a76xx_post(&io3, "https://care.example", "/x", "t", "k", "{}", &status, NULL, 0) == IRA_MODEM_ERROR);
    CHECK(strstr(h.sent, "AT+HTTPTERM\r\n") != NULL && status == 0);

    /* No HTTPACTION result in time: a timeout, not a status. */
    static const char *const SLOW[] = {"OK", "OK", "OK", "OK", "DOWNLOAD", "OK", "OK", NULL, "OK"};
    fake_t s = {.replies = SLOW, .n_replies = 9};
    ira_at_io_t io4 = {fw, fr, &s};
    CHECK(ira_a76xx_post(&io4, "https://care.example", "/x", "t", "k", "{}", &status, NULL, 0) == IRA_MODEM_TIMEOUT && status == 0);

    /* Pairing: no token header, and the response body is read back for the device token. */
    static const char *const PAIR[] = {"OK", "OK", "OK", "DOWNLOAD", "OK", "OK", "+HTTPACTION: 1,201,73",
        "+HTTPREAD: 73", "{\"id\":\"d1\",\"person_id\":\"p1\",\"status\":\"paired\",\"device_token\":\"tok-abc\"}",
        "+HTTPREAD: 0", "OK"};
    fake_t pr = {.replies = PAIR, .n_replies = 11};
    ira_at_io_t iop = {fw, fr, &pr};
    char resp[200], tok[64];
    CHECK(ira_a76xx_post(&iop, "https://care.example", "/api/v1/care/devices/pair", "", "",
                         "{\"pairing_code\":\"123456\"}", &status, resp, sizeof resp) == IRA_MODEM_OK && status == 201);
    CHECK(strstr(pr.sent, "USERDATA") == NULL && strstr(pr.sent, "AT+HTTPREAD=0,73\r\n") != NULL);
    CHECK(ira_json_string(resp, "device_token", tok, sizeof tok) && strcmp(tok, "tok-abc") == 0);
    CHECK(!ira_json_string(resp, "missing", tok, sizeof tok));

    /* Registration: home (1) and roaming (5) count, searching (2) does not. */
    static const char *const REG_HOME[] = {"OK", "+CEREG: 0,1", "OK"};
    static const char *const REG_SEARCH[] = {"OK", "+CEREG: 0,2", "OK"};
    fake_t r1 = {.replies = REG_HOME, .n_replies = 3}, r2 = {.replies = REG_SEARCH, .n_replies = 3};
    ira_at_io_t i1 = {fw, fr, &r1}, i2 = {fw, fr, &r2};
    CHECK(ira_a76xx_ready(&i1) == IRA_MODEM_OK);
    CHECK(ira_a76xx_ready(&i2) == IRA_MODEM_NOT_REGISTERED);

    /* Alert bodies, as the watch sends them. */
    ira_alert_t a;
    CHECK(ira_alert_fall(&a, 3.456f, 0, "inc-1", 1, "bench-1-7"));
    CHECK(strcmp(a.body, "{\"peak_g\":3.46,\"still_seconds\":0,\"incident_id\":\"inc-1\",\"detection\":1}") == 0);
    CHECK(strcmp(a.path, "/api/v1/care/devices/me/fall") == 0);
    CHECK(ira_alert_help(&a, "button", NULL, "bench-1-8") && strcmp(a.body, "{\"via\":\"button\",\"note\":\"\"}") == 0);
    CHECK(ira_alert_help(&a, "fall", "inc-1", "k") && strstr(a.body, "\"incident_id\":\"inc-1\"") != NULL);
    CHECK(ira_alert_fall_ok(&a, "k") && strcmp(a.path, IRA_PATH_FALL_OK) == 0 && strcmp(a.body, "{}") == 0);
    CHECK(!ira_alert_fall(&a, 3.0f, 0, "bad\"id", 1, "k"));
    char key[IRA_KEY_MAX];
    ira_alert_key(key, "bench01", 3, 12);
    CHECK(strcmp(key, "bench01-3-12") == 0);

    /* Outcomes. */
    CHECK(ira_send_outcome(201) == IRA_SEND_DONE && ira_send_outcome(0) == IRA_SEND_RETRY);
    CHECK(ira_send_outcome(503) == IRA_SEND_RETRY && ira_send_outcome(401) == IRA_SEND_UNAUTHORISED);
    CHECK(ira_send_outcome(422) == IRA_SEND_REFUSED);

    /* The outbox: one key per event for every attempt; backs off 5, 10, 20 s; held once. */
    ira_outbox_t o; ira_outbox_init(&o);
    ira_alert_t help; ira_alert_help(&help, "button", NULL, "bench-1-1");
    CHECK(ira_outbox_add(&o, &help) && ira_outbox_add(&o, &help) && o.count == 1);
    n_status = 3; statuses[0] = 503; statuses[1] = 0; statuses[2] = 503; calls = 0;
    CHECK(ira_outbox_drain(&o, 0, post, NULL) == 0 && o.items[0].next_attempt_ms == 5000);
    CHECK(ira_outbox_drain(&o, 4999, post, NULL) == 0 && calls == 1);          /* still waiting */
    CHECK(ira_outbox_drain(&o, 5000, post, NULL) == 0 && o.items[0].next_attempt_ms == 15000);
    CHECK(ira_outbox_drain(&o, 15000, post, NULL) == 0 && o.items[0].next_attempt_ms == 35000);
    CHECK(ira_outbox_drain(&o, 35000, post, NULL) == 1 && o.count == 0 && calls == 4);
    CHECK(strcmp(last_key, "bench-1-1") == 0);
    /* A refused token stops the queue. */
    ira_outbox_add(&o, &help);
    n_status = 1; statuses[0] = 401; calls = 0;
    CHECK(ira_outbox_drain(&o, 0, post, NULL) == 0 && o.unauthorised && o.count == 1);
    CHECK_DONE("test_modem_and_alert");
}
