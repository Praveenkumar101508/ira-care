#include "ira_ota.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ira_modem_a76xx.h"

bool ira_ota_request_body(char *out, size_t cap, const char *build_fingerprint, int rollback_index) {
    if (strchr(build_fingerprint, '"') || strchr(build_fingerprint, '\\')) return false;
    const int n = snprintf(out, cap, "{\"build_fingerprint\":\"%s\",\"rollback_index\":%d}", build_fingerprint, rollback_index);
    return n > 0 && (size_t)n < cap;
}

/* Finds "key": and returns a pointer to the value's first character, or NULL. */
static const char *json_value(const char *json, const char *key) {
    char pat[80];
    if (snprintf(pat, sizeof pat, "\"%s\"", key) >= (int)sizeof pat) return NULL;
    const char *p = strstr(json, pat);
    if (!p) return NULL;
    p += strlen(pat);
    while (*p == ' ') p++;
    if (*p++ != ':') return NULL;
    while (*p == ' ') p++;
    return p;
}

bool ira_json_int(const char *json, const char *key, long *out) {
    const char *p = json_value(json, key);
    if (!p || (*p != '-' && (*p < '0' || *p > '9'))) return false;
    char *end;
    *out = strtol(p, &end, 10);
    return end != p && (*end == ',' || *end == '}' || *end == ' ');
}

/* A JSON string value with the escapes the server's encoder produces (\" \\ \/ \n \t). The manifest
 * travels inside the response as one such string, so its quotes are escaped. */
static bool json_string_unescaped(const char *json, const char *key, char *out, size_t cap) {
    const char *p = json_value(json, key);
    if (!p || *p++ != '"') return false;
    size_t n = 0;
    while (*p && *p != '"') {
        char c = *p++;
        if (c == '\\') {
            const char e = *p++;
            if (e == 'n') c = '\n'; else if (e == 't') c = '\t';
            else if (e == '"' || e == '\\' || e == '/') c = e;
            else return false;   /* \uXXXX and anything else: the manifest never holds them */
        }
        if (n + 1 >= cap) return false;
        out[n++] = c;
    }
    if (*p != '"') return false;
    out[n] = 0;
    return true;
}

static int b64val(char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

int ira_base64_decode(const char *in, uint8_t *out, size_t cap) {
    size_t n = 0;
    uint32_t acc = 0;
    int bits = 0;
    for (; *in && *in != '='; in++) {
        const int v = b64val(*in);
        if (v < 0) return -1;
        acc = (acc << 6) | (uint32_t)v;
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            if (n >= cap) return -1;
            out[n++] = (uint8_t)(acc >> bits);
        }
    }
    while (*in == '=') in++;
    return *in ? -1 : (int)n;
}

static bool hex_to_bytes(const char *hex, uint8_t out[32]) {
    if (strlen(hex) != 64) return false;
    for (int i = 0; i < 32; i++) {
        unsigned v;
        char pair[3] = {hex[2 * i], hex[2 * i + 1], 0};
        for (int k = 0; k < 2; k++)
            if (!((pair[k] >= '0' && pair[k] <= '9') || (pair[k] >= 'a' && pair[k] <= 'f'))) return false;
        if (sscanf(pair, "%2x", &v) != 1) return false;
        out[i] = (uint8_t)v;
    }
    return true;
}

static int64_t days_from_civil(int y, int m, int d) {
    y -= m <= 2;
    const int64_t era = (y >= 0 ? y : y - 399) / 400;
    const int yoe = (int)(y - era * 400);
    const int doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    const int doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

bool ira_iso_to_epoch(const char *iso, int64_t *out) {
    int y, mo, d, h, mi, s;
    int used = 0;
    if (sscanf(iso, "%4d-%2d-%2dT%2d:%2d:%2d%n", &y, &mo, &d, &h, &mi, &s, &used) != 6 || used != 19) return false;
    if (mo < 1 || mo > 12 || d < 1 || d > 31 || h > 23 || mi > 59 || s > 60) return false;
    const char *p = iso + 19;
    if (*p == '.') { p++; while (*p >= '0' && *p <= '9') p++; }   /* fractional seconds */
    int64_t off = 0;
    if (*p == 'Z') p++;
    else if (*p == '+' || *p == '-') {
        int oh, om;
        if (sscanf(p + 1, "%2d:%2d", &oh, &om) != 2) return false;
        off = (oh * 60 + om) * 60;
        if (*p == '-') off = -off;
        p += 6;
    } else return false;
    if (*p) return false;
    *out = days_from_civil(y, mo, d) * 86400 + h * 3600 + mi * 60 + s - off;
    return true;
}

ira_ota_result_t ira_ota_check(const char *response, const char *device_id, int64_t now, int current_rollback_index,
                               uint32_t partition_size, ira_ota_verify_fn verify, void *verify_ctx,
                               ira_ota_manifest_t *m) {
    static char manifest[1024];   /* the manifest bytes exactly as signed */
    char sig_b64[128], key_id[40], algorithm[16];
    uint8_t sig[96];
    memset(m, 0, sizeof *m);
    if (!json_string_unescaped(response, "manifest", manifest, sizeof manifest) ||
        !ira_json_string(response, "signature", sig_b64, sizeof sig_b64) ||
        !ira_json_string(response, "key_id", key_id, sizeof key_id) ||
        !ira_json_string(response, "algorithm", algorithm, sizeof algorithm))
        return IRA_OTA_BAD_ENVELOPE;
    const int sig_len = ira_base64_decode(sig_b64, sig, sizeof sig);
    if (sig_len <= 0) return IRA_OTA_BAD_ENVELOPE;
    if (!verify) return IRA_OTA_NO_VERIFIER;
    if (!verify(verify_ctx, (const uint8_t *)manifest, strlen(manifest), sig, (size_t)sig_len, key_id)) return IRA_OTA_BAD_SIGNATURE;

    long schema, rollback, size;
    char did[IRA_OTA_ID_MAX], sha_hex[72], expires[48];
    if (!ira_json_int(manifest, "schema", &schema) || schema != 1) return IRA_OTA_BAD_MANIFEST;
    if (!ira_json_string(manifest, "device_id", did, sizeof did) ||
        !ira_json_string(manifest, "release_id", m->release_id, sizeof m->release_id) ||
        !ira_json_string(manifest, "version", m->version, sizeof m->version) ||
        !ira_json_string(manifest, "build_fingerprint", m->build_fingerprint, sizeof m->build_fingerprint) ||
        !ira_json_int(manifest, "rollback_index", &rollback) ||
        !ira_json_string(manifest, "url", m->url, sizeof m->url) ||
        !ira_json_string(manifest, "sha256", sha_hex, sizeof sha_hex) || !hex_to_bytes(sha_hex, m->sha256) ||
        !ira_json_int(manifest, "size", &size) || size <= 0 ||
        !ira_json_string(manifest, "expires_at", expires, sizeof expires) || !ira_iso_to_epoch(expires, &m->expires_at))
        return IRA_OTA_BAD_MANIFEST;
    m->rollback_index = (int)rollback;
    m->size = (uint32_t)size;
    if (strcmp(did, device_id) != 0) return IRA_OTA_WRONG_DEVICE;
    if (m->expires_at <= now) return IRA_OTA_EXPIRED;
    if (m->rollback_index < current_rollback_index) return IRA_OTA_ROLLBACK;
    if (m->size > partition_size) return IRA_OTA_TOO_LARGE;
    if (strncmp(m->url, "https://", 8) != 0) return IRA_OTA_NOT_HTTPS;
    return IRA_OTA_OK;
}

void ira_ota_download_begin(ira_ota_download_t *d, const ira_ota_manifest_t *m) {
    ira_sha256_init(&d->sha);
    d->received = 0;
    d->expected_size = m->size;
    memcpy(d->expected_sha, m->sha256, 32);
    d->overrun = false;
}

bool ira_ota_download_feed(ira_ota_download_t *d, const uint8_t *bytes, size_t n) {
    if (d->overrun || (uint64_t)d->received + n > d->expected_size) { d->overrun = true; return false; }
    ira_sha256_update(&d->sha, bytes, n);
    d->received += (uint32_t)n;
    return true;
}

bool ira_ota_download_finish(ira_ota_download_t *d) {
    uint8_t digest[32];
    ira_sha256_final(&d->sha, digest);
    return !d->overrun && d->received == d->expected_size && memcmp(digest, d->expected_sha, 32) == 0;
}
