#include "ira_modem_a76xx.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CMD_MS 3000
#define ACTION_MS 60000

static int send_line(const ira_at_io_t *io, const char *line) {
    if (io->write(io->ctx, line, strlen(line))) return -1;
    return io->write(io->ctx, "\r\n", 2);
}

/* Read lines until one starts with any of the given prefixes; copies it to out. -1 on timeout. */
static int expect(const ira_at_io_t *io, const char *const *prefixes, int n, char *out, size_t cap, int timeout_ms) {
    char line[256];
    for (int guard = 0; guard < 32; guard++) {
        const int len = io->read_line(io->ctx, line, sizeof line, timeout_ms);
        if (len < 0) return -1;
        if (len == 0) continue;
        for (int i = 0; i < n; i++)
            if (strncmp(line, prefixes[i], strlen(prefixes[i])) == 0) {
                if (out && cap) {   /* truncated to the caller's buffer on purpose */
                    size_t l = strlen(line);
                    if (l >= cap) l = cap - 1;
                    memcpy(out, line, l);
                    out[l] = 0;
                }
                return i;
            }
    }
    return -1;
}

static ira_modem_result_t command(const ira_at_io_t *io, const char *line) {
    static const char *const ok_err[] = {"OK", "ERROR", "+CME ERROR"};
    if (send_line(io, line)) return IRA_MODEM_ERROR;
    const int r = expect(io, ok_err, 3, NULL, 0, CMD_MS);
    if (r == 0) return IRA_MODEM_OK;
    return r < 0 ? IRA_MODEM_TIMEOUT : IRA_MODEM_ERROR;
}

/* Text placed inside an AT string parameter: no quote, backslash or control character. */
static int at_safe(const char *s) {
    for (; *s; s++)
        if (*s == '"' || *s == '\\' || (unsigned char)*s < 0x20) return 0;
    return 1;
}

ira_modem_result_t ira_a76xx_ready(const ira_at_io_t *io) {
    if (command(io, "AT") != IRA_MODEM_OK && command(io, "AT") != IRA_MODEM_OK) return IRA_MODEM_NO_ANSWER;
    static const char *const reg[] = {"+CEREG:"};
    char line[64];
    if (send_line(io, "AT+CEREG?") || expect(io, reg, 1, line, sizeof line, CMD_MS) != 0) return IRA_MODEM_NOT_REGISTERED;
    static const char *const ok[] = {"OK"};
    (void)expect(io, ok, 1, NULL, 0, CMD_MS);
    const char *comma = strchr(line, ',');
    const int stat = comma ? atoi(comma + 1) : -1;
    return (stat == 1 || stat == 5) ? IRA_MODEM_OK : IRA_MODEM_NOT_REGISTERED;
}

static ira_modem_result_t read_chunks(const ira_at_io_t *io, ira_read_bytes_fn read_bytes, size_t length, size_t chunk,
                                      ira_sink_fn sink, void *sink_ctx);

static ira_modem_result_t post_impl(const ira_at_io_t *io, const char *base_url, const char *path, const char *query,
                                    const char *token, const char *idempotency_key, const char *content_type,
                                    const uint8_t *body, size_t body_len, int *http_status, char *resp, size_t resp_cap,
                                    ira_read_bytes_fn read_bytes, size_t chunk, ira_sink_fn sink, void *sink_ctx, size_t *total) {
    char cmd[512];
    *http_status = 0;
    if (total) *total = 0;
    if (resp && resp_cap) resp[0] = 0;
    if (!at_safe(base_url) || !at_safe(path) || !at_safe(query) || !at_safe(token) || !at_safe(idempotency_key) ||
        !at_safe(content_type))
        return IRA_MODEM_BAD_INPUT;
    if (strncmp(base_url, "https://", 8) != 0) return IRA_MODEM_BAD_INPUT; /* the device token only travels over TLS */
    if (body_len == 0 || body_len > IRA_A76XX_BODY_MAX) return IRA_MODEM_BAD_INPUT;

    ira_modem_result_t r = command(io, "AT+HTTPINIT");
    if (r != IRA_MODEM_OK) {
        /* A session left open by an earlier failure: close it and start once more. */
        (void)command(io, "AT+HTTPTERM");
        if ((r = command(io, "AT+HTTPINIT")) != IRA_MODEM_OK) return r;
    }
    if (snprintf(cmd, sizeof cmd, "AT+HTTPPARA=\"URL\",\"%s%s%s%s\"", base_url, path, query[0] ? "?" : "", query) >= (int)sizeof cmd) { r = IRA_MODEM_BAD_INPUT; goto term; }
    if ((r = command(io, cmd)) != IRA_MODEM_OK) goto term;
    if (snprintf(cmd, sizeof cmd, "AT+HTTPPARA=\"CONTENT\",\"%s\"", content_type) >= (int)sizeof cmd) { r = IRA_MODEM_BAD_INPUT; goto term; }
    if ((r = command(io, cmd)) != IRA_MODEM_OK) goto term;
    /* BENCH-CHECK: custom headers, separated by the characters \r\n as the manual shows. */
    if (token[0] || idempotency_key[0]) {
        if (snprintf(cmd, sizeof cmd, "AT+HTTPPARA=\"USERDATA\",\"X-Device-Token: %s\\r\\nX-Idempotency-Key: %s\"",
                     token, idempotency_key) >= (int)sizeof cmd) { r = IRA_MODEM_BAD_INPUT; goto term; }
        if ((r = command(io, cmd)) != IRA_MODEM_OK) goto term;
    }

    snprintf(cmd, sizeof cmd, "AT+HTTPDATA=%u,%d", (unsigned)body_len, body_len > 4096 ? 120000 : 10000);
    if (send_line(io, cmd)) { r = IRA_MODEM_ERROR; goto term; }
    {
        static const char *const dl[] = {"DOWNLOAD", "ERROR"};
        const int got = expect(io, dl, 2, NULL, 0, CMD_MS);
        if (got != 0) { r = got < 0 ? IRA_MODEM_TIMEOUT : IRA_MODEM_ERROR; goto term; }
        if (io->write(io->ctx, (const char *)body, body_len)) { r = IRA_MODEM_ERROR; goto term; }
        static const char *const ok_err[] = {"OK", "ERROR"};
        const int done = expect(io, ok_err, 2, NULL, 0, CMD_MS);
        if (done != 0) { r = done < 0 ? IRA_MODEM_TIMEOUT : IRA_MODEM_ERROR; goto term; }
    }
    if ((r = command(io, "AT+HTTPACTION=1")) != IRA_MODEM_OK) goto term;
    {
        static const char *const act[] = {"+HTTPACTION:"};
        char line[96];
        if (expect(io, act, 1, line, sizeof line, ACTION_MS) != 0) { r = IRA_MODEM_TIMEOUT; goto term; }
        /* +HTTPACTION: <method>,<status>,<length> */
        const char *c1 = strchr(line, ',');
        *http_status = c1 ? atoi(c1 + 1) : 0;
        const char *c2 = c1 ? strchr(c1 + 1, ',') : NULL;
        const int length = c2 ? atoi(c2 + 1) : 0;
        r = IRA_MODEM_OK;
        if (read_bytes && length > 0 && *http_status >= 200 && *http_status < 300) {
            if (total) *total = (size_t)length;
            r = read_chunks(io, read_bytes, (size_t)length, chunk, sink, sink_ctx);
        } else if (resp && resp_cap > 1 && length > 0) {
            /* +HTTPREAD: <n>, then the data on its own line(s), then +HTTPREAD: 0 */
            const int want = length < (int)resp_cap - 1 ? length : (int)resp_cap - 1;
            snprintf(cmd, sizeof cmd, "AT+HTTPREAD=0,%d", want);
            static const char *const hdr[] = {"+HTTPREAD:"};
            if (send_line(io, cmd) || expect(io, hdr, 1, NULL, 0, CMD_MS) != 0) goto term;
            size_t used = 0;
            char part[256];
            for (int guard = 0; guard < 64; guard++) {
                const int len = io->read_line(io->ctx, part, sizeof part, CMD_MS);
                if (len < 0 || strncmp(part, "+HTTPREAD:", 10) == 0) break;
                if (len == 0) continue;
                size_t take = (size_t)len;
                if (used + take > resp_cap - 1) take = resp_cap - 1 - used;
                memcpy(resp + used, part, take);
                used += take;
            }
            resp[used] = 0;
        }
    }
term:
    (void)command(io, "AT+HTTPTERM");
    return r;
}

ira_modem_result_t ira_a76xx_post_bytes(const ira_at_io_t *io, const char *base_url, const char *path, const char *query,
                                        const char *token, const char *idempotency_key, const char *content_type,
                                        const uint8_t *body, size_t body_len, int *http_status, char *resp,
                                        size_t resp_cap) {
    return post_impl(io, base_url, path, query, token, idempotency_key, content_type, body, body_len, http_status, resp,
                     resp_cap, NULL, 0, NULL, NULL, NULL);
}

ira_modem_result_t ira_a76xx_post_fetch(const ira_at_io_t *io, ira_read_bytes_fn read_bytes, const char *base_url,
                                        const char *path, const char *token, const char *content_type, const uint8_t *body,
                                        size_t body_len, size_t chunk, ira_sink_fn sink, void *sink_ctx, int *http_status,
                                        size_t *total) {
    if (!read_bytes || !sink || chunk == 0) return IRA_MODEM_BAD_INPUT;
    return post_impl(io, base_url, path, "", token, "", content_type, body, body_len, http_status, NULL, 0, read_bytes, chunk,
                     sink, sink_ctx, total);
}

ira_modem_result_t ira_a76xx_post(const ira_at_io_t *io, const char *base_url, const char *path, const char *token,
                                  const char *idempotency_key, const char *body, int *http_status,
                                  char *resp, size_t resp_cap) {
    const size_t body_len = strlen(body);
    if (body_len > 4096) return IRA_MODEM_BAD_INPUT;   /* a JSON body this size is a mistake */
    return ira_a76xx_post_bytes(io, base_url, path, "", token, idempotency_key, "application/json",
                                (const uint8_t *)body, body_len, http_status, resp, resp_cap);
}

/* +HTTPREAD=<offset>,<len> loops over a binary response of length bytes, each piece to sink. */
static ira_modem_result_t read_chunks(const ira_at_io_t *io, ira_read_bytes_fn read_bytes, size_t length, size_t chunk,
                                      ira_sink_fn sink, void *sink_ctx) {
    char cmd[64];
    uint8_t *buf = malloc(chunk);
    if (!buf) return IRA_MODEM_ERROR;
    ira_modem_result_t r = IRA_MODEM_OK;
    for (size_t off = 0; off < length;) {
        const size_t want = length - off < chunk ? length - off : chunk;
        snprintf(cmd, sizeof cmd, "AT+HTTPREAD=%u,%u", (unsigned)off, (unsigned)want);
        static const char *const hdr[] = {"+HTTPREAD:"};
        char head[64];
        if (send_line(io, cmd) || expect(io, hdr, 1, head, sizeof head, CMD_MS) != 0) { r = IRA_MODEM_ERROR; break; }
        const long got = atol(head + 10);
        if (got <= 0 || (size_t)got > want) { r = IRA_MODEM_ERROR; break; }
        if (read_bytes(io->ctx, buf, (size_t)got, CMD_MS) != (int)got) { r = IRA_MODEM_TIMEOUT; break; }
        if (!sink(sink_ctx, buf, (size_t)got)) { r = IRA_MODEM_BAD_INPUT; break; }
        off += (size_t)got;
        static const char *const tail[] = {"+HTTPREAD: 0", "OK"};
        (void)expect(io, tail, 2, NULL, 0, CMD_MS);
    }
    free(buf);
    return r;
}

ira_modem_result_t ira_a76xx_get(const ira_at_io_t *io, ira_read_bytes_fn read_bytes, const char *url, const char *token,
                                 size_t chunk, ira_sink_fn sink, void *sink_ctx, int *http_status, size_t *total) {
    char cmd[512];
    *http_status = 0;
    *total = 0;
    if (!at_safe(url) || !at_safe(token) || chunk == 0) return IRA_MODEM_BAD_INPUT;
    if (strncmp(url, "https://", 8) != 0) return IRA_MODEM_BAD_INPUT;
    ira_modem_result_t r = command(io, "AT+HTTPINIT");
    if (r != IRA_MODEM_OK) {
        (void)command(io, "AT+HTTPTERM");
        if ((r = command(io, "AT+HTTPINIT")) != IRA_MODEM_OK) return r;
    }
    if (snprintf(cmd, sizeof cmd, "AT+HTTPPARA=\"URL\",\"%s\"", url) >= (int)sizeof cmd) { r = IRA_MODEM_BAD_INPUT; goto term; }
    if ((r = command(io, cmd)) != IRA_MODEM_OK) goto term;
    if (token[0]) {
        if (snprintf(cmd, sizeof cmd, "AT+HTTPPARA=\"USERDATA\",\"X-Device-Token: %s\"", token) >= (int)sizeof cmd) { r = IRA_MODEM_BAD_INPUT; goto term; }
        if ((r = command(io, cmd)) != IRA_MODEM_OK) goto term;
    }
    if ((r = command(io, "AT+HTTPACTION=0")) != IRA_MODEM_OK) goto term;
    {
        static const char *const act[] = {"+HTTPACTION:"};
        char line[96];
        if (expect(io, act, 1, line, sizeof line, ACTION_MS) != 0) { r = IRA_MODEM_TIMEOUT; goto term; }
        const char *c1 = strchr(line, ',');
        *http_status = c1 ? atoi(c1 + 1) : 0;
        const char *c2 = c1 ? strchr(c1 + 1, ',') : NULL;
        const long length = c2 ? atol(c2 + 1) : 0;
        r = IRA_MODEM_OK;
        if (length <= 0 || *http_status < 200 || *http_status >= 300) goto term;
        *total = (size_t)length;
        r = read_chunks(io, read_bytes, (size_t)length, chunk, sink, sink_ctx);
    }
term:
    (void)command(io, "AT+HTTPTERM");
    return r;
}

bool ira_a76xx_clock(const ira_at_io_t *io, char *out, size_t cap) {
    static const char *const cclk[] = {"+CCLK:", "ERROR"};
    if (send_line(io, "AT+CCLK?")) return false;
    if (expect(io, cclk, 2, out, cap, CMD_MS) != 0) return false;
    static const char *const ok[] = {"OK", "ERROR"};
    (void)expect(io, ok, 2, NULL, 0, CMD_MS);
    return strstr(out, "/") != NULL;
}

bool ira_json_string(const char *json, const char *key, char *out, size_t cap) {
    char pat[64];
    if (snprintf(pat, sizeof pat, "\"%s\"", key) >= (int)sizeof pat) return false;
    const char *p = strstr(json, pat);
    if (!p) return false;
    p += strlen(pat);
    while (*p == ' ') p++;
    if (*p++ != ':') return false;
    while (*p == ' ') p++;
    if (*p++ != '"') return false;
    const char *end = strchr(p, '"');
    if (!end || (size_t)(end - p) >= cap) return false;
    memcpy(out, p, (size_t)(end - p));
    out[end - p] = 0;
    return true;
}
