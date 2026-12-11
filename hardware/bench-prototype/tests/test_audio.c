/* Audio framing for /devices/me/listen (the 15-second cap), the WAV IRA's voice arrives in, the
 * beep fallback when the network or the server fails, and the modem's binary upload. */
#include <string.h>

#include "check.h"
#include "ira_audio.h"
#include "ira_modem_a76xx.h"

static int16_t pcm[IRA_AUDIO_MAX_SAMPLES + 100];

/* ---- a fake modem that records what was sent ---- */
typedef struct { uint8_t *sent; size_t len, cap; const char *const *replies; int n, next; const uint8_t *data; size_t data_len, data_pos; } fake_t;
static int fw(void *ctx, const char *d, size_t n) {
    fake_t *f = ctx;
    if (f->len + n > f->cap) return -1;
    memcpy(f->sent + f->len, d, n); f->len += n;
    return 0;
}
static int fr(void *ctx, char *buf, size_t cap, int timeout_ms) {
    (void)timeout_ms;
    fake_t *f = ctx;
    if (f->next >= f->n || !f->replies[f->next]) { f->next++; return -1; }
    snprintf(buf, cap, "%s", f->replies[f->next++]);
    return (int)strlen(buf);
}

static int frb(void *ctx, uint8_t *buf, size_t n, int ms) {
    (void)ms;
    fake_t *f = ctx;
    if (f->data_pos + n > f->data_len) return -1;
    memcpy(buf, f->data + f->data_pos, n); f->data_pos += n;
    return (int)n;
}
typedef struct { uint8_t buf[256]; size_t len; } wav_sink_t;
static bool wav_sink(void *ctx, const uint8_t *b, size_t n) {
    wav_sink_t *s = ctx;
    if (s->len + n > sizeof s->buf) return false;
    memcpy(s->buf + s->len, b, n); s->len += n;
    return true;
}

int main(void) {
    /* ---- capture holds the 15-second limit whatever is pushed ---- */
    ira_capture_t c;
    ira_capture_init(&c, pcm, sizeof pcm / sizeof pcm[0]);   /* a bigger buffer than the limit */
    CHECK(c.cap == IRA_AUDIO_MAX_SAMPLES);
    static int32_t frames[IRA_AUDIO_RATE];   /* one second of I2S frames */
    for (size_t i = 0; i < IRA_AUDIO_RATE; i++) frames[i] = ((int32_t)(i % 2000) - 1000) * 65536;   /* the sample in the top 16 bits */
    for (int s = 0; s < 14; s++) CHECK(ira_capture_push_i2s32(&c, frames, IRA_AUDIO_RATE) == IRA_AUDIO_RATE);
    CHECK(!c.full);
    CHECK(ira_capture_seconds(&c) > 13.99f && ira_capture_seconds(&c) < 14.01f);
    /* the 15th second fills it exactly; a 16th takes nothing */
    CHECK(ira_capture_push_i2s32(&c, frames, IRA_AUDIO_RATE) == IRA_AUDIO_RATE);
    CHECK(c.full);
    CHECK(ira_capture_push_i2s32(&c, frames, IRA_AUDIO_RATE) == 0);
    CHECK(c.n == IRA_AUDIO_MAX_SAMPLES);
    CHECK(ira_capture_seconds(&c) == 15.0f);
    CHECK(ira_capture_wav_bytes(&c) == 480044);
    CHECK(ira_capture_within_limit(&c));
    /* the I2S 32-bit slot's top 16 bits are the sample */
    CHECK(pcm[1000] == 0 && pcm[1001] == 1 && pcm[999] == -1);

    /* ---- the WAV header the server's decoder reads (RIFF, fmt PCM, 16 kHz mono 16-bit, data) ---- */
    uint8_t hdr[IRA_WAV_HEADER];
    CHECK(ira_capture_wav_header(&c, hdr) == 480044);
    CHECK(memcmp(hdr, "RIFF", 4) == 0 && memcmp(hdr + 8, "WAVEfmt ", 8) == 0 && memcmp(hdr + 36, "data", 4) == 0);
    CHECK(hdr[20] == 1 && hdr[22] == 1);                                 /* PCM, mono */
    CHECK(hdr[24] == 0x80 && hdr[25] == 0x3e && hdr[26] == 0 && hdr[27] == 0); /* 16000 */
    CHECK(hdr[34] == 16);
    CHECK((hdr[40] | hdr[41] << 8 | hdr[42] << 16 | hdr[43] << 24) == 480000);
    /* and the file we make parses as the file we play */
    static uint8_t file[IRA_WAV_HEADER + 2 * IRA_AUDIO_MAX_SAMPLES];
    memcpy(file, hdr, IRA_WAV_HEADER);
    memcpy(file + IRA_WAV_HEADER, pcm, 2 * IRA_AUDIO_MAX_SAMPLES);
    ira_wav_t w;
    CHECK(ira_wav_parse(file, sizeof file, &w));
    CHECK(w.rate == 16000 && w.channels == 1 && w.bits == 16 && w.frames == IRA_AUDIO_MAX_SAMPLES);
    CHECK(ira_wav_sample(&w, 1001) == 1);

    /* a small buffer: the cap is the buffer; a short capture is a shorter file */
    int16_t small[800];
    ira_capture_t s;
    ira_capture_init(&s, small, 800);
    int16_t ten[10] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10};
    CHECK(ira_capture_push_pcm16(&s, ten, 10) == 10);
    CHECK(ira_capture_wav_bytes(&s) == 64);
    CHECK(ira_capture_within_limit(&s));

    /* ---- IRA's voice: a 24 kHz WAV as /devices/me/speech answers it ---- */
    uint8_t v[64] = "RIFF";
    memcpy(v + 8, "WAVEfmt ", 8);
    v[16] = 16; v[20] = 1; v[22] = 1; v[24] = 0xc0; v[25] = 0x5d; v[32] = 2; v[34] = 16;   /* 24000 Hz */
    memcpy(v + 36, "data", 4); v[40] = 8;
    v[44] = 0x10; v[45] = 0x27; v[46] = 0xf0; v[47] = 0xd8;   /* 10000, -10000 */
    CHECK(ira_wav_parse(v, 52, &w));
    CHECK(w.rate == 24000 && w.frames == 4);
    CHECK(ira_wav_sample(&w, 0) == 10000 && ira_wav_sample(&w, 1) == -10000 && ira_wav_sample(&w, 99) == 0);
    /* a chunk before data (LIST) is skipped */
    uint8_t v2[80];
    memcpy(v2, v, 36); memcpy(v2 + 36, "LIST", 4); v2[40] = 4; v2[41] = v2[42] = v2[43] = 0; memset(v2 + 44, 'x', 4);
    memcpy(v2 + 48, v + 36, 16);
    CHECK(ira_wav_parse(v2, 64, &w) && w.frames == 4 && ira_wav_sample(&w, 1) == -10000);
    /* negative controls: not a WAV, compressed, 8-bit, no data, truncated header */
    CHECK(!ira_wav_parse((const uint8_t *)"ID3\x04\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00", 14, &w));
    uint8_t bad[64]; memcpy(bad, v, 52); bad[20] = 3; CHECK(!ira_wav_parse(bad, 52, &w));          /* float */
    memcpy(bad, v, 52); bad[34] = 8; CHECK(!ira_wav_parse(bad, 52, &w));                            /* 8-bit */
    memcpy(bad, v, 52); bad[40] = 0; CHECK(!ira_wav_parse(bad, 44, &w));                            /* no samples */
    CHECK(!ira_wav_parse(v, 30, &w));                                                               /* cut */

    /* ---- beeps replace IRA's line when the network or the server fails ---- */
    CHECK(ira_beep_for_status(200, true) == IRA_BEEP_NONE);
    CHECK(ira_beep_for_status(0, true) == IRA_BEEP_NO_NETWORK);
    CHECK(ira_beep_for_status(200, false) == IRA_BEEP_NO_NETWORK);
    CHECK(ira_beep_for_status(503, true) == IRA_BEEP_SERVER);
    CHECK(ira_beep_for_status(413, true) == IRA_BEEP_SERVER);
    CHECK(ira_beep_for_status(401, true) == IRA_BEEP_SERVER);
    int16_t tone[160];
    ira_tone(tone, 160, 16000, 1000, 8000);   /* 1 kHz: 8 samples per half wave */
    CHECK(tone[0] == 8000 && tone[7] == 8000 && tone[8] == -8000 && tone[15] == -8000 && tone[16] == 8000);

    /* ---- the upload: audio/wav, the context in the query, binary bytes sent whole ---- */
    static uint8_t sent[600000];
    static const char *const replies[] = {"OK", "OK", "OK", "OK", "DOWNLOAD", "OK", "OK", "", "+HTTPACTION: 1,200,80",
                                          "OK", "+HTTPREAD: 80", "{\"text\":\"yes\",\"language\":\"en\",\"duration_s\":2.0}",
                                          "+HTTPREAD: 0", "OK"};
    fake_t f = {sent, 0, sizeof sent, replies, 14, 0, NULL, 0, 0};
    ira_at_io_t io = {fw, fr, &f};
    int status = 0;
    char resp[200];
    CHECK(ira_a76xx_post_bytes(&io, "https://care.example", IRA_PATH_LISTEN, "context=answer&checkin_id=abc", "tok", "k1",
                               "audio/wav", file, sizeof file, &status, resp, sizeof resp) == IRA_MODEM_OK);
    CHECK(status == 200);
    CHECK(strstr(resp, "\"text\":\"yes\"") != NULL);
    sent[f.len] = 0;
    const char *at = (const char *)sent;
    CHECK(strstr(at, "AT+HTTPPARA=\"URL\",\"https://care.example/api/v1/care/devices/me/listen?context=answer&checkin_id=abc\"") != NULL);
    CHECK(strstr(at, "AT+HTTPPARA=\"CONTENT\",\"audio/wav\"") != NULL);
    CHECK(strstr(at, "AT+HTTPDATA=480044,120000") != NULL);
    CHECK(strstr(at, "X-Device-Token: tok") != NULL);
    /* the file's bytes went out exactly once, after the DOWNLOAD prompt */
    const char *dl = strstr(at, "AT+HTTPDATA=480044,120000\r\n");
    CHECK(dl != NULL && memcmp(dl + strlen("AT+HTTPDATA=480044,120000\r\n"), file, sizeof file) == 0);
    /* over the server's cap: refused before anything is sent */
    fake_t f2 = {sent, 0, sizeof sent, replies, 14, 0, NULL, 0, 0};
    ira_at_io_t io2 = {fw, fr, &f2};
    CHECK(ira_a76xx_post_bytes(&io2, "https://care.example", IRA_PATH_LISTEN, "", "tok", "", "audio/wav", file,
                               IRA_LISTEN_MAX_BYTES + 1, &status, NULL, 0) == IRA_MODEM_BAD_INPUT);
    CHECK(f2.len == 0);
    /* never over plain http */
    CHECK(ira_a76xx_post_bytes(&io2, "http://care.example", IRA_PATH_LISTEN, "", "tok", "", "audio/wav", file, 100,
                               &status, NULL, 0) == IRA_MODEM_BAD_INPUT);
    /* the server fails: the caller gets the status and chooses beeps */
    static const char *const fail[] = {"OK", "OK", "OK", "OK", "DOWNLOAD", "OK", "OK", "", "+HTTPACTION: 1,503,60", "OK"};
    fake_t f3 = {sent, 0, sizeof sent, fail, 10, 0, NULL, 0, 0};
    ira_at_io_t io3 = {fw, fr, &f3};
    CHECK(ira_a76xx_post_bytes(&io3, "https://care.example", IRA_PATH_LISTEN, "", "tok", "", "audio/wav", file, 1000,
                               &status, NULL, 0) == IRA_MODEM_OK);
    CHECK(status == 503 && ira_beep_for_status(status, true) == IRA_BEEP_SERVER);
    /* the modem does not answer: no status, the no-network beeps */
    static const char *const dead[] = {NULL};
    fake_t f4 = {sent, 0, sizeof sent, dead, 1, 0, NULL, 0, 0};
    ira_at_io_t io4 = {fw, fr, &f4};
    CHECK(ira_a76xx_post_bytes(&io4, "https://care.example", IRA_PATH_LISTEN, "", "tok", "", "audio/wav", file, 1000,
                               &status, NULL, 0) != IRA_MODEM_OK);
    CHECK(status == 0 && ira_beep_for_status(status, true) == IRA_BEEP_NO_NETWORK);
    /* ---- IRA's voice fetched as binary: POST /devices/me/speech, chunked HTTPREAD into a buffer ---- */
    {
        static const char *const speech[] = {"OK", "OK", "OK", "OK", "DOWNLOAD", "OK", "OK", "", "+HTTPACTION: 1,200,52",
                                             "+HTTPREAD: 40", "+HTTPREAD: 0", "OK", "+HTTPREAD: 12", "+HTTPREAD: 0", "OK", "OK"};
        fake_t fs = {sent, 0, sizeof sent, speech, 16, 0, v, 52, 0};
        ira_at_io_t ios = {fw, fr, &fs};
        wav_sink_t got = {{0}, 0};
        size_t total = 0;
        const char *say = "{\"text\":\"Hello.\"}";
        CHECK(ira_a76xx_post_fetch(&ios, frb, "https://care.example", IRA_PATH_SPEECH, "tok", "application/json", (const uint8_t *)say,
                                   strlen(say), 40, wav_sink, &got, &status, &total) == IRA_MODEM_OK);
        CHECK(status == 200 && total == 52 && got.len == 52 && memcmp(got.buf, v, 52) == 0);
        CHECK(ira_wav_parse(got.buf, got.len, &w) && w.rate == 24000 && w.frames == 4);
        sent[fs.len] = 0;
        CHECK(strstr((const char *)sent, "AT+HTTPREAD=0,40\r\n") != NULL && strstr((const char *)sent, "AT+HTTPREAD=40,12\r\n") != NULL);
        /* the server refuses (no voice set up): nothing read, the caller beeps */
        static const char *const refused[] = {"OK", "OK", "OK", "OK", "DOWNLOAD", "OK", "OK", "", "+HTTPACTION: 1,503,40", "OK"};
        fake_t fr2 = {sent, 0, sizeof sent, refused, 10, 0, v, 52, 0};
        ira_at_io_t ior = {fw, fr, &fr2};
        wav_sink_t none = {{0}, 0};
        CHECK(ira_a76xx_post_fetch(&ior, frb, "https://care.example", IRA_PATH_SPEECH, "tok", "application/json", (const uint8_t *)say,
                                   strlen(say), 40, wav_sink, &none, &status, &total) == IRA_MODEM_OK);
        CHECK(status == 503 && none.len == 0 && ira_beep_for_status(status, true) == IRA_BEEP_SERVER);
    }

    /* ---- the modem's clock, for a reading's time stamp ---- */
    static const char *const clock[] = {"+CCLK: \"26/12/11,14:05:09+00\"", "OK"};
    fake_t fc = {sent, 0, sizeof sent, clock, 2, 0, NULL, 0, 0};
    ira_at_io_t ioc = {fw, fr, &fc};
    char line[64];
    CHECK(ira_a76xx_clock(&ioc, line, sizeof line) && strcmp(line, "+CCLK: \"26/12/11,14:05:09+00\"") == 0);
    CHECK(memcmp(sent, "AT+CCLK?\r\n", 10) == 0);
    static const char *const noclock[] = {"ERROR"};
    fake_t fn = {sent, 0, sizeof sent, noclock, 1, 0, NULL, 0, 0};
    ira_at_io_t ion = {fw, fr, &fn};
    CHECK(!ira_a76xx_clock(&ion, line, sizeof line));
    CHECK_DONE("test_audio");
}
