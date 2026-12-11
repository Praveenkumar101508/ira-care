#include "ira_audio.h"

#include <string.h>

void ira_capture_init(ira_capture_t *c, int16_t *buf, size_t cap_samples) {
    c->pcm = buf;
    c->cap = cap_samples < IRA_AUDIO_MAX_SAMPLES ? cap_samples : IRA_AUDIO_MAX_SAMPLES;
    c->n = 0;
    c->full = false;
}

static size_t room(ira_capture_t *c, size_t n) {
    const size_t left = c->cap - c->n;
    if (n >= left) { c->full = true; return left; }
    return n;
}

size_t ira_capture_push_i2s32(ira_capture_t *c, const int32_t *frames, size_t n) {
    const size_t take = room(c, n);
    for (size_t i = 0; i < take; i++) c->pcm[c->n + i] = (int16_t)(frames[i] >> 16);
    c->n += take;
    return take;
}

size_t ira_capture_push_pcm16(ira_capture_t *c, const int16_t *samples, size_t n) {
    const size_t take = room(c, n);
    memcpy(c->pcm + c->n, samples, take * sizeof *samples);
    c->n += take;
    return take;
}

float ira_capture_seconds(const ira_capture_t *c) { return (float)c->n / IRA_AUDIO_RATE; }

static void le32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }
static void le16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }

size_t ira_capture_wav_header(const ira_capture_t *c, uint8_t out[IRA_WAV_HEADER]) {
    const uint32_t data = (uint32_t)(c->n * 2);
    memcpy(out, "RIFF", 4); le32(out + 4, 36 + data); memcpy(out + 8, "WAVE", 4);
    memcpy(out + 12, "fmt ", 4); le32(out + 16, 16); le16(out + 20, 1); le16(out + 22, 1);
    le32(out + 24, IRA_AUDIO_RATE); le32(out + 28, IRA_AUDIO_RATE * 2); le16(out + 32, 2); le16(out + 34, 16);
    memcpy(out + 36, "data", 4); le32(out + 40, data);
    return IRA_WAV_HEADER + data;
}

size_t ira_capture_wav_bytes(const ira_capture_t *c) { return IRA_WAV_HEADER + c->n * 2; }

bool ira_capture_within_limit(const ira_capture_t *c) {
    return c->n <= IRA_AUDIO_MAX_SAMPLES && ira_capture_wav_bytes(c) <= IRA_LISTEN_MAX_BYTES;
}

static uint32_t rd32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }
static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }

bool ira_wav_parse(const uint8_t *b, size_t len, ira_wav_t *out) {
    memset(out, 0, sizeof *out);
    if (len < 12 || memcmp(b, "RIFF", 4) != 0 || memcmp(b + 8, "WAVE", 4) != 0) return false;
    size_t pos = 12;
    bool fmt = false;
    while (pos + 8 <= len) {
        const uint32_t size = rd32(b + pos + 4);
        const uint8_t *body = b + pos + 8;
        if (size > len - pos - 8) {
            if (memcmp(b + pos, "data", 4) != 0) return false;   /* a chunk past the end */
        }
        if (memcmp(b + pos, "fmt ", 4) == 0) {
            if (size < 16) return false;
            const uint16_t code = rd16(body);
            out->channels = rd16(body + 2);
            out->rate = rd32(body + 4);
            out->bits = rd16(body + 14);
            if (code != 1 || out->bits != 16 || out->channels < 1 || out->channels > 2 || out->rate < 8000 || out->rate > 48000)
                return false;    /* PCM 16-bit only: the server sends nothing else */
            fmt = true;
        } else if (memcmp(b + pos, "data", 4) == 0) {
            if (!fmt) return false;
            out->data = body;
            out->data_len = size <= len - pos - 8 ? size : len - pos - 8;   /* a short file plays what it has */
            out->frames = out->data_len / (2u * out->channels);
            return out->frames > 0;
        }
        pos += 8 + size + (size & 1);
    }
    return false;
}

int16_t ira_wav_sample(const ira_wav_t *w, size_t i) {
    if (i >= w->frames) return 0;
    const uint8_t *p = w->data + i * 2u * w->channels;
    return (int16_t)rd16(p);
}

ira_beep_t ira_beep_for_status(int http_status, bool modem_ok) {
    if (!modem_ok || http_status == 0) return IRA_BEEP_NO_NETWORK;
    if (http_status >= 200 && http_status < 300) return IRA_BEEP_NONE;
    return IRA_BEEP_SERVER;
}

void ira_tone(int16_t *buf, size_t n, uint32_t rate, uint32_t hz, int16_t amp) {
    const size_t half = hz ? rate / (2 * hz) : n;
    for (size_t i = 0; i < n; i++) buf[i] = (half && (i / half) % 2) ? (int16_t)-amp : amp;
}
