/* Audio on the bench board: the SPH0645 microphone on I2S0 (RX), the MAX98357A amplifier on I2S1
 * (TX). Hold the Talk button to record (up to 15 s, the server's limit, held by ira_capture), release
 * to send the WAV to POST /devices/me/listen?context=talk; the server's first NDJSON line is what it
 * heard, the sentences after it are IRA's answer, each spoken through POST /devices/me/speech and
 * played. If the modem or the server fails, the wearer hears a beep pattern instead (ira_audio.h):
 * the help and fall lines never wait for the network (the device module buzzes at once). */
#include <stdlib.h>
#include <string.h>

#include "esp_heap_caps.h"

#include "driver/gpio.h"
#include "driver/i2s_std.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

#include "board.h"
#include "ira_audio.h"

static i2s_chan_handle_t s_rx, s_tx;
static QueueHandle_t s_beep_q;
static int16_t *s_pcm;            /* IRA_AUDIO_MAX_SAMPLES samples: 480 KB, from PSRAM when there is one */
static uint8_t *s_reply;          /* the speech WAV, up to 1 MB */
#define REPLY_MAX 1000000

static void amp_open(uint32_t rate) {
    if (s_tx) { i2s_channel_disable(s_tx); i2s_del_channel(s_tx); s_tx = NULL; }
    i2s_chan_config_t cc = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
    ESP_ERROR_CHECK(i2s_new_channel(&cc, &s_tx, NULL));
    i2s_std_config_t std = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(rate),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {.mclk = I2S_GPIO_UNUSED, .bclk = CONFIG_IRA_PIN_AMP_BCLK, .ws = CONFIG_IRA_PIN_AMP_LRC,
                     .dout = CONFIG_IRA_PIN_AMP_DIN, .din = I2S_GPIO_UNUSED},
    };
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(s_tx, &std));
    ESP_ERROR_CHECK(i2s_channel_enable(s_tx));
}

static void play_pcm(const int16_t *pcm, size_t n) {
    size_t written = 0;
    i2s_channel_write(s_tx, pcm, n * sizeof *pcm, &written, pdMS_TO_TICKS(30000));
}

/* The beep pattern: count beeps of 1 kHz, 150 ms on and 100 ms off, at 16 kHz. */
static void play_beeps(int count) {
    static int16_t tone[2400], gap[1600];
    ira_tone(tone, sizeof tone / sizeof tone[0], IRA_AUDIO_RATE, 1000, 6000);
    memset(gap, 0, sizeof gap);
    amp_open(IRA_AUDIO_RATE);
    for (int i = 0; i < count; i++) { play_pcm(tone, 2400); play_pcm(gap, 1600); }
}

void board_beep(int count) { if (s_beep_q) xQueueSend(s_beep_q, &count, 0); }

typedef struct { uint8_t *buf; size_t len, cap; } reply_t;
static bool reply_sink(void *ctx, const uint8_t *b, size_t n) {
    reply_t *r = ctx;
    if (r->len + n > r->cap) return false;
    memcpy(r->buf + r->len, b, n); r->len += n;
    return true;
}

/* IRA's line in IRA's voice: POST /devices/me/speech, play the WAV at its own rate; beeps if not. */
static void say(const char *text) {
    char body[512];
    size_t n = 0;
    memcpy(body, "{\"text\":\"", 9); n = 9;
    for (const char *p = text; *p && n < sizeof body - 4; p++) {
        if (*p == '"' || *p == '\\') body[n++] = '\\';
        body[n++] = *p;
    }
    memcpy(body + n, "\"}", 3); n += 2;
    int status = 0;
    size_t total = 0;
    reply_t reply = {s_reply, 0, REPLY_MAX};
    board_modem_lock();
    const ira_modem_result_t r = ira_a76xx_post_fetch(&g_at, board_uart_read_bytes, CONFIG_IRA_BASE_URL, IRA_PATH_SPEECH, g_token,
                                                      "application/json", (const uint8_t *)body, n, 4096, reply_sink, &reply,
                                                      &status, &total);
    board_modem_unlock();
    ira_wav_t w;
    if (r != IRA_MODEM_OK || status != 200 || reply.len != total || !ira_wav_parse(s_reply, reply.len, &w)) {
        const ira_beep_t beep = ira_beep_for_status(status, r == IRA_MODEM_OK);
        board_log("event,speech,modem=%d,status=%d,beeps=%d", (int)r, status, (int)(beep ? beep : IRA_BEEP_SERVER));
        play_beeps((int)(beep ? beep : IRA_BEEP_SERVER));
        return;
    }
    amp_open(w.rate);
    static int16_t chunk[1024];
    for (size_t i = 0; i < w.frames; i += 1024) {
        const size_t n_frames = w.frames - i < 1024 ? w.frames - i : 1024;
        for (size_t k = 0; k < n_frames; k++) chunk[k] = ira_wav_sample(&w, i + k);
        play_pcm(chunk, n_frames);
    }
    board_log("event,speech,ok,%u frames at %u Hz", (unsigned)w.frames, (unsigned)w.rate);
}

/* Records while the Talk button is held, then sends and speaks the answer. */
static void talk_once(void) {
    ira_capture_t cap;
    ira_capture_init(&cap, s_pcm, IRA_AUDIO_MAX_SAMPLES);
    static int32_t frames[512];
    ESP_ERROR_CHECK(i2s_channel_enable(s_rx));
    while (gpio_get_level(CONFIG_IRA_PIN_TALK) == 0 && !cap.full) {
        size_t got = 0;
        if (i2s_channel_read(s_rx, frames, sizeof frames, &got, pdMS_TO_TICKS(100)) == ESP_OK)
            ira_capture_push_i2s32(&cap, frames, got / sizeof frames[0]);
    }
    i2s_channel_disable(s_rx);
    if (ira_capture_seconds(&cap) < 0.3f) return;   /* a tap, not a recording */
    /* the WAV: header in front of the samples, in one buffer the modem sends whole */
    uint8_t *wav = (uint8_t *)s_pcm - IRA_WAV_HEADER;   /* s_pcm was allocated with room before it */
    const size_t len = ira_capture_wav_header(&cap, wav);
    if (!ira_capture_within_limit(&cap) || !CONFIG_IRA_BASE_URL[0]) return;
    int status = 0;
    board_modem_lock();
    const ira_modem_result_t r = ira_a76xx_post_bytes(&g_at, CONFIG_IRA_BASE_URL, IRA_PATH_LISTEN, "context=talk", g_token, "",
                                                      "audio/wav", wav, len, &status, (char *)s_reply, REPLY_MAX);
    board_modem_unlock();
    board_log("event,listen,%.1fs,modem=%d,status=%d", (double)ira_capture_seconds(&cap), (int)r, status);
    memset(s_pcm, 0, IRA_AUDIO_MAX_SAMPLES * sizeof *s_pcm);   /* the recording is gone once sent */
    const ira_beep_t beep = ira_beep_for_status(status, r == IRA_MODEM_OK);
    if (beep != IRA_BEEP_NONE) { play_beeps((int)beep); return; }
    /* NDJSON: the first line is what was heard; each later line with "sentence" is spoken */
    char *line = strtok((char *)s_reply, "\n");
    bool spoke = false;
    while (line) {
        char sentence[400];
        if (ira_json_string(line, "sentence", sentence, sizeof sentence) && sentence[0]) { say(sentence); spoke = true; }
        line = strtok(NULL, "\n");
    }
    if (!spoke) play_beeps(IRA_BEEP_NOT_HEARD);
}

static void audio_task(void *arg) {
    (void)arg;
    for (;;) {
        int beeps;
        if (xQueueReceive(s_beep_q, &beeps, 0) == pdTRUE) { play_beeps(beeps); continue; }
        if (gpio_get_level(CONFIG_IRA_PIN_TALK) == 0) { talk_once(); continue; }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}

void audio_start(void) {
    /* buffers: PSRAM when the board has it (the N8R8 does), else internal RAM (then the capture is
     * capped by what is free; ira_capture_init clamps to the 15-second limit either way) */
    uint8_t *raw = heap_caps_malloc(IRA_WAV_HEADER + IRA_AUDIO_MAX_SAMPLES * sizeof(int16_t), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!raw) raw = malloc(IRA_WAV_HEADER + IRA_AUDIO_MAX_SAMPLES * sizeof(int16_t));
    s_reply = heap_caps_malloc(REPLY_MAX, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!s_reply) s_reply = malloc(REPLY_MAX);
    if (!raw || !s_reply) { board_log("event,audio,no memory"); return; }
    s_pcm = (int16_t *)(raw + IRA_WAV_HEADER);

    gpio_config_t in = {.pin_bit_mask = 1ULL << CONFIG_IRA_PIN_TALK, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE};
    gpio_config(&in);
    /* the microphone: SPH0645 is a 32-bit-slot, left-channel device at 16 kHz */
    i2s_chan_config_t cc = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    ESP_ERROR_CHECK(i2s_new_channel(&cc, NULL, &s_rx));
    i2s_std_config_t std = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(IRA_AUDIO_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {.mclk = I2S_GPIO_UNUSED, .bclk = CONFIG_IRA_PIN_MIC_BCLK, .ws = CONFIG_IRA_PIN_MIC_LRCL,
                     .dout = I2S_GPIO_UNUSED, .din = CONFIG_IRA_PIN_MIC_DOUT},
    };
    std.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;   /* SEL pin low on the breakout */
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(s_rx, &std));
    s_beep_q = xQueueCreate(4, sizeof(int));
    xTaskCreate(audio_task, "ira_audio", 12288, NULL, 3, NULL);
    board_log("event,audio,ok");
}
