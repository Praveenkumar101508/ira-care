/* SHA-256 against the published vectors; the OTA manifest rules against a test key; the download
 * digest check; the chunked GET through the modem. The test verifier is a keyed digest
 * (SHA-256 over test key + manifest bytes): it proves the plumbing passes the exact bytes to the
 * verifier and refuses a tampered manifest or a wrong key. Ed25519 itself is not in ESP-IDF, so
 * the board's verifier is an open decision (ira_ota.h). */
#include <stdio.h>
#include <string.h>

#include "check.h"
#include "ira_modem_a76xx.h"
#include "ira_ota.h"
#include "ira_sha256.h"

static const char TEST_KEY[] = "ira-ota-test-key-not-a-real-key";
static const char OTHER_KEY[] = "some-other-key";

static void keyed_digest(const char *key, const uint8_t *msg, size_t len, uint8_t out[32]) {
    ira_sha256_t s;
    ira_sha256_init(&s);
    ira_sha256_update(&s, key, strlen(key));
    ira_sha256_update(&s, msg, len);
    ira_sha256_final(&s, out);
}
static bool test_verify(void *ctx, const uint8_t *msg, size_t len, const uint8_t *sig, size_t sig_len, const char *key_id) {
    uint8_t want[32];
    keyed_digest(ctx, msg, len, want);
    return sig_len == 32 && strcmp(key_id, "testkey0") == 0 && memcmp(sig, want, 32) == 0;
}
static int verifier_calls;
static bool counting_verify(void *ctx, const uint8_t *msg, size_t len, const uint8_t *sig, size_t sig_len, const char *key_id) {
    verifier_calls++;
    return test_verify(ctx, msg, len, sig, sig_len, key_id);
}

static void b64(const uint8_t *in, size_t n, char *out) {
    static const char t[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t o = 0;
    for (size_t i = 0; i < n; i += 3) {
        const uint32_t v = (uint32_t)in[i] << 16 | (i + 1 < n ? (uint32_t)in[i + 1] << 8 : 0) | (i + 2 < n ? in[i + 2] : 0);
        out[o++] = t[v >> 18]; out[o++] = t[(v >> 12) & 63];
        out[o++] = i + 1 < n ? t[(v >> 6) & 63] : '='; out[o++] = i + 2 < n ? t[v & 63] : '=';
    }
    out[o] = 0;
}

/* The server's envelope for a manifest, signed with key (care/ota.py sign()). The manifest travels
 * as a JSON string, so its quotes are escaped. */
static void envelope(const char *manifest, const char *key, char *out, size_t cap) {
    uint8_t sig[32];
    char sig64[64], esc[2048];
    keyed_digest(key, (const uint8_t *)manifest, strlen(manifest), sig);
    b64(sig, 32, sig64);
    size_t e = 0;
    for (const char *p = manifest; *p; p++) { if (*p == '"') esc[e++] = '\\'; esc[e++] = *p; }
    esc[e] = 0;
    snprintf(out, cap, "{\"algorithm\":\"Ed25519\",\"key_id\":\"testkey0\",\"manifest\":\"%s\",\"signature\":\"%s\"}", esc, sig64);
}

static const char IMAGE[] = "not a real image, just bytes for the digest check";
#define IMAGE_LEN (sizeof IMAGE - 1)

static void manifest_for(char *out, size_t cap, const char *device, int rollback, const char *expires, const char *url, long size,
                         const uint8_t sha[32]) {
    char hex[65];
    ira_sha256_hex(sha, hex);
    snprintf(out, cap,
             "{\"build_fingerprint\":\"ira-bench/esp32s3:1.1.0\",\"device_id\":\"%s\",\"expires_at\":\"%s\","
             "\"issued_at\":\"2026-12-11T14:00:00.000001+00:00\",\"payload\":{\"sha256\":\"%s\",\"size\":%ld,\"url\":\"%s\"},"
             "\"release_id\":\"rel-7\",\"rollback_index\":%d,\"schema\":1,\"version\":\"1.1.0\"}",
             device, expires, hex, size, url, rollback);
}

/* ---- a fake modem for the GET ---- */
typedef struct { const char *const *replies; int n, next; const uint8_t *data; size_t data_len, data_pos; char sent[2048]; size_t sl; } fake_t;
static int fw(void *ctx, const char *d, size_t n) { fake_t *f = ctx; if (f->sl + n >= sizeof f->sent) return -1; memcpy(f->sent + f->sl, d, n); f->sl += n; f->sent[f->sl] = 0; return 0; }
static int fr(void *ctx, char *buf, size_t cap, int ms) { (void)ms; fake_t *f = ctx; if (f->next >= f->n || !f->replies[f->next]) { f->next++; return -1; } snprintf(buf, cap, "%s", f->replies[f->next++]); return (int)strlen(buf); }
static int frb(void *ctx, uint8_t *buf, size_t n, int ms) { (void)ms; fake_t *f = ctx; if (f->data_pos + n > f->data_len) return -1; memcpy(buf, f->data + f->data_pos, n); f->data_pos += n; return (int)n; }
static bool sink(void *ctx, const uint8_t *b, size_t n) { return ira_ota_download_feed(ctx, b, n); }

int main(void) {
    /* ---- SHA-256: FIPS 180-4 vectors ---- */
    uint8_t d[32];
    char hex[65];
    ira_sha256_t s;
    ira_sha256_init(&s); ira_sha256_update(&s, "abc", 3); ira_sha256_final(&s, d); ira_sha256_hex(d, hex);
    CHECK(strcmp(hex, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad") == 0);
    ira_sha256_init(&s); ira_sha256_final(&s, d); ira_sha256_hex(d, hex);
    CHECK(strcmp(hex, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855") == 0);
    ira_sha256_init(&s);
    ira_sha256_update(&s, "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", 56);
    ira_sha256_final(&s, d); ira_sha256_hex(d, hex);
    CHECK(strcmp(hex, "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1") == 0);
    /* one million 'a', fed in odd-sized pieces */
    ira_sha256_init(&s);
    { char a[997]; memset(a, 'a', sizeof a); size_t left = 1000000; while (left) { const size_t n = left < sizeof a ? left : sizeof a; ira_sha256_update(&s, a, n); left -= n; } }
    ira_sha256_final(&s, d); ira_sha256_hex(d, hex);
    CHECK(strcmp(hex, "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0") == 0);

    /* ---- base64, ISO time, JSON ints ---- */
    uint8_t out[16];
    CHECK(ira_base64_decode("aGVsbG8=", out, sizeof out) == 5 && memcmp(out, "hello", 5) == 0);
    CHECK(ira_base64_decode("aGVsbG8gd29ybGQ=", out, sizeof out) == 11);
    CHECK(ira_base64_decode("aGk=", out, 1) == -1);
    CHECK(ira_base64_decode("a!b=", out, sizeof out) == -1);
    int64_t t;
    CHECK(ira_iso_to_epoch("1970-01-01T00:00:00Z", &t) && t == 0);
    CHECK(ira_iso_to_epoch("2026-12-11T14:05:09+00:00", &t) && t == 1796997909);
    CHECK(ira_iso_to_epoch("2026-12-11T14:05:09.123456+00:00", &t) && t == 1796997909);
    CHECK(ira_iso_to_epoch("2026-12-11T15:05:09+01:00", &t) && t == 1796997909);
    CHECK(!ira_iso_to_epoch("2026-12-11 14:05:09", &t));
    CHECK(!ira_iso_to_epoch("2026-12-11T14:05:09", &t));
    long v;
    CHECK(ira_json_int("{\"a\":1,\"rollback_index\":12}", "rollback_index", &v) && v == 12);
    CHECK(!ira_json_int("{\"rollback_index\":\"12\"}", "rollback_index", &v));

    /* ---- the request body ---- */
    char body[200];
    CHECK(ira_ota_request_body(body, sizeof body, "ira-bench/esp32s3:1.0.0", 3));
    CHECK(strcmp(body, "{\"build_fingerprint\":\"ira-bench/esp32s3:1.0.0\",\"rollback_index\":3}") == 0);
    CHECK(!ira_ota_request_body(body, sizeof body, "x\"y", 3));

    /* ---- the manifest rules against the test key ---- */
    uint8_t image_sha[32];
    ira_sha256_init(&s); ira_sha256_update(&s, IMAGE, IMAGE_LEN); ira_sha256_final(&s, image_sha);
    const int64_t now = 1796997909;   /* 2026-12-11T14:05:09Z */
    char manifest[1024], env[2048];
    ira_ota_manifest_t m;
    manifest_for(manifest, sizeof manifest, "dev-1", 4, "2026-12-11T15:05:09+00:00", "https://cdn.example/ira.bin", IMAGE_LEN, image_sha);
    envelope(manifest, TEST_KEY, env, sizeof env);
    CHECK(ira_ota_check(env, "dev-1", now, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_OK);
    CHECK(strcmp(m.release_id, "rel-7") == 0 && strcmp(m.version, "1.1.0") == 0 && m.rollback_index == 4);
    CHECK(strcmp(m.url, "https://cdn.example/ira.bin") == 0 && m.size == IMAGE_LEN && memcmp(m.sha256, image_sha, 32) == 0);
    CHECK(m.expires_at == now + 3600);
    /* the same rollback index is allowed (a re-offer); a lower one never */
    CHECK(ira_ota_check(env, "dev-1", now, 4, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_OK);
    CHECK(ira_ota_check(env, "dev-1", now, 5, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_ROLLBACK);
    /* no verifier wired: fail closed, the manifest is not even read */
    CHECK(ira_ota_check(env, "dev-1", now, 3, 1572864, NULL, NULL, &m) == IRA_OTA_NO_VERIFIER);
    CHECK(m.url[0] == 0);
    /* signed with another key */
    char env_other[2048];
    envelope(manifest, OTHER_KEY, env_other, sizeof env_other);
    CHECK(ira_ota_check(env_other, "dev-1", now, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_BAD_SIGNATURE);
    /* one byte of the manifest changed after signing (the rollback index 4 -> 9) */
    char env_tampered[2048];
    strcpy(env_tampered, env);
    char *ri = strstr(env_tampered, "rollback_index\\\":4");
    CHECK(ri != NULL);
    if (ri) ri[strlen("rollback_index\\\":")] = '9';
    CHECK(ira_ota_check(env_tampered, "dev-1", now, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_BAD_SIGNATURE);
    /* the verifier is called exactly once, with the manifest bytes and not the envelope */
    verifier_calls = 0;
    CHECK(ira_ota_check(env, "dev-1", now, 3, 1572864, counting_verify, (void *)TEST_KEY, &m) == IRA_OTA_OK && verifier_calls == 1);
    /* for another device */
    CHECK(ira_ota_check(env, "dev-2", now, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_WRONG_DEVICE);
    /* expired */
    CHECK(ira_ota_check(env, "dev-1", now + 3600, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_EXPIRED);
    /* too large for the partition */
    CHECK(ira_ota_check(env, "dev-1", now, 3, 10, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_TOO_LARGE);
    /* a plain-http payload URL, even when signed */
    manifest_for(manifest, sizeof manifest, "dev-1", 4, "2026-12-11T15:05:09+00:00", "http://cdn.example/ira.bin", IMAGE_LEN, image_sha);
    envelope(manifest, TEST_KEY, env, sizeof env);
    CHECK(ira_ota_check(env, "dev-1", now, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_NOT_HTTPS);
    /* a malformed manifest (no payload) and a malformed envelope */
    envelope("{\"schema\":1,\"device_id\":\"dev-1\"}", TEST_KEY, env, sizeof env);
    CHECK(ira_ota_check(env, "dev-1", now, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_BAD_MANIFEST);
    CHECK(ira_ota_check("{\"detail\":\"No update\"}", "dev-1", now, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_BAD_ENVELOPE);
    CHECK(ira_ota_check("{\"manifest\":\"{}\",\"signature\":\"***\",\"key_id\":\"k\",\"algorithm\":\"Ed25519\"}", "dev-1", now, 3,
                        1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_BAD_ENVELOPE);

    /* ---- the download: digest and size checked as bytes arrive ---- */
    manifest_for(manifest, sizeof manifest, "dev-1", 4, "2026-12-11T15:05:09+00:00", "https://cdn.example/ira.bin", IMAGE_LEN, image_sha);
    envelope(manifest, TEST_KEY, env, sizeof env);
    CHECK(ira_ota_check(env, "dev-1", now, 3, 1572864, test_verify, (void *)TEST_KEY, &m) == IRA_OTA_OK);
    ira_ota_download_t dl;
    ira_ota_download_begin(&dl, &m);
    CHECK(ira_ota_download_feed(&dl, (const uint8_t *)IMAGE, 10));
    CHECK(ira_ota_download_feed(&dl, (const uint8_t *)IMAGE + 10, IMAGE_LEN - 10));
    CHECK(ira_ota_download_finish(&dl));
    /* a changed byte */
    uint8_t bad[IMAGE_LEN]; memcpy(bad, IMAGE, IMAGE_LEN); bad[3] ^= 1;
    ira_ota_download_begin(&dl, &m);
    CHECK(ira_ota_download_feed(&dl, bad, IMAGE_LEN) && !ira_ota_download_finish(&dl));
    /* short, and too long */
    ira_ota_download_begin(&dl, &m);
    CHECK(ira_ota_download_feed(&dl, (const uint8_t *)IMAGE, IMAGE_LEN - 1) && !ira_ota_download_finish(&dl));
    ira_ota_download_begin(&dl, &m);
    CHECK(ira_ota_download_feed(&dl, (const uint8_t *)IMAGE, IMAGE_LEN));
    CHECK(!ira_ota_download_feed(&dl, (const uint8_t *)"x", 1) && !ira_ota_download_finish(&dl));

    /* ---- the chunked GET through the modem, into the download check ---- */
    static const char *const get_ok[] = {"OK", "OK", "OK", "OK", "", "+HTTPACTION: 0,200,49",
                                         "+HTTPREAD: 20", "+HTTPREAD: 0", "OK",
                                         "+HTTPREAD: 20", "+HTTPREAD: 0", "OK",
                                         "+HTTPREAD: 9", "+HTTPREAD: 0", "OK", "OK"};
    fake_t f = {get_ok, 16, 0, (const uint8_t *)IMAGE, IMAGE_LEN, 0, {0}, 0};
    ira_at_io_t io = {fw, fr, &f};
    int status = 0;
    size_t total = 0;
    ira_ota_download_begin(&dl, &m);
    CHECK(ira_a76xx_get(&io, frb, m.url, "tok", 20, sink, &dl, &status, &total) == IRA_MODEM_OK);
    CHECK(status == 200 && total == IMAGE_LEN);
    CHECK(ira_ota_download_finish(&dl));
    CHECK(strstr(f.sent, "AT+HTTPPARA=\"URL\",\"https://cdn.example/ira.bin\"") != NULL);
    CHECK(strstr(f.sent, "AT+HTTPACTION=0") != NULL);
    CHECK(strstr(f.sent, "AT+HTTPREAD=0,20") != NULL && strstr(f.sent, "AT+HTTPREAD=20,20") != NULL && strstr(f.sent, "AT+HTTPREAD=40,9") != NULL);
    CHECK(strstr(f.sent, "AT+HTTPTERM") != NULL);
    /* the server says 404: nothing is read */
    static const char *const get_404[] = {"OK", "OK", "OK", "OK", "", "+HTTPACTION: 0,404,19", "OK"};
    fake_t f4 = {get_404, 7, 0, (const uint8_t *)IMAGE, IMAGE_LEN, 0, {0}, 0};
    ira_at_io_t io4 = {fw, fr, &f4};
    ira_ota_download_begin(&dl, &m);
    CHECK(ira_a76xx_get(&io4, frb, m.url, "tok", 20, sink, &dl, &status, &total) == IRA_MODEM_OK);
    CHECK(status == 404 && dl.received == 0 && strstr(f4.sent, "HTTPREAD") == NULL);
    /* never over plain http */
    CHECK(ira_a76xx_get(&io4, frb, "http://cdn.example/ira.bin", "tok", 20, sink, &dl, &status, &total) == IRA_MODEM_BAD_INPUT);
    CHECK_DONE("test_ota");
}
