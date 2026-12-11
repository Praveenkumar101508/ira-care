/* Audio for a watch with no recogniser of its own (docs/hardware/MCU_ROUTE.md, D-146):
 *
 *   capture   the SPH0645 I2S microphone's 32-bit frames become 16 kHz mono 16-bit PCM, held to the
 *             server's limit of 15 seconds (`care/listen.py`: MAX_SECONDS, MAX_BYTES) by the buffer
 *             itself, so a recording can never be sent over the limit; a WAV header is written in
 *             front and the whole file goes to POST /devices/me/listen;
 *   playback  the WAV that POST /devices/me/speech answers (IRA's own voice, 24 kHz mono 16-bit,
 *             `care/voice.py`) is parsed into samples for the MAX98357A I2S amplifier;
 *   beeps     when the network or the server fails, IRA's lines are replaced by a beep pattern the
 *             amplifier plays from a tone made here. Help and fall lines never wait for the network:
 *             the device module buzzes before anything is sent (ira_device.c), and this keeps it so.
 *
 * No board code here: the board gives frames in and takes samples out. Tested on the host. */
#ifndef IRA_AUDIO_H
#define IRA_AUDIO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define IRA_AUDIO_RATE 16000
#define IRA_AUDIO_MAX_SECONDS 15
#define IRA_AUDIO_MAX_SAMPLES (IRA_AUDIO_RATE * IRA_AUDIO_MAX_SECONDS)   /* 240,000 */
#define IRA_WAV_HEADER 44
/* The server's cap on the whole body (care/listen.py MAX_BYTES). 15 s of 16 kHz mono 16-bit PCM
 * with its header is 480,044 bytes, under it. */
#define IRA_LISTEN_MAX_BYTES 1000000
#define IRA_PATH_LISTEN "/api/v1/care/devices/me/listen"
#define IRA_PATH_SPEECH "/api/v1/care/devices/me/speech"

/* ---- capture ---- */
typedef struct {
    int16_t *pcm;      /* the caller's buffer, at most IRA_AUDIO_MAX_SAMPLES */
    size_t cap;        /* in samples */
    size_t n;          /* samples held */
    bool full;         /* the cap was reached: nothing more is taken */
} ira_capture_t;

/* cap is clamped to IRA_AUDIO_MAX_SAMPLES: the 15-second limit holds whatever buffer is given. */
void ira_capture_init(ira_capture_t *c, int16_t *buf, size_t cap_samples);
/* SPH0645 frames: 32-bit slots, the 18-bit sample left-justified; only the top 16 bits are kept.
 * Returns the number of frames taken (fewer than n once the cap is reached). */
size_t ira_capture_push_i2s32(ira_capture_t *c, const int32_t *frames, size_t n);
/* Plain 16-bit samples (a test, or another microphone). */
size_t ira_capture_push_pcm16(ira_capture_t *c, const int16_t *samples, size_t n);
float ira_capture_seconds(const ira_capture_t *c);
/* The WAV header for what is held, so the body is header + pcm bytes; the body size in bytes. */
size_t ira_capture_wav_header(const ira_capture_t *c, uint8_t out[IRA_WAV_HEADER]);
size_t ira_capture_wav_bytes(const ira_capture_t *c);
/* True when the whole file fits the server's cap (always, for a capture made here). */
bool ira_capture_within_limit(const ira_capture_t *c);

/* ---- WAV in: IRA's voice ---- */
typedef struct {
    uint32_t rate;
    uint16_t channels;
    uint16_t bits;
    const uint8_t *data;   /* points into the caller's bytes */
    size_t data_len;
    size_t frames;
} ira_wav_t;

/* Parses a RIFF/WAVE file with 16-bit PCM; false for anything else (a compressed file, 8-bit,
 * float, a truncated header). The server answers only 16-bit PCM. */
bool ira_wav_parse(const uint8_t *bytes, size_t len, ira_wav_t *out);
/* The sample at frame i, channel 0, as the amplifier takes it. */
int16_t ira_wav_sample(const ira_wav_t *w, size_t i);

/* ---- beeps ---- */
/* Why IRA's line is replaced by beeps. The number is the beep count the wearer hears. */
typedef enum {
    IRA_BEEP_NONE = 0,
    IRA_BEEP_NO_NETWORK = 4,     /* the modem is not registered or did not answer */
    IRA_BEEP_SERVER = 5,         /* the server refused or failed (a 4xx or 5xx, or no speech set up) */
    IRA_BEEP_NOT_HEARD = 6,      /* the recording held no words */
} ira_beep_t;

/* The beep pattern for an HTTP status (0: no answer) from the speech or listen route. */
ira_beep_t ira_beep_for_status(int http_status, bool modem_ok);
/* Fills buf with a tone: n samples of a square wave at hz, amplitude amp, at rate. */
void ira_tone(int16_t *buf, size_t n, uint32_t rate, uint32_t hz, int16_t amp);

#ifdef __cplusplus
}
#endif
#endif
