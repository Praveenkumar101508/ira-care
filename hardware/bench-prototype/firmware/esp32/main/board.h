/* What the board files share: the modem (one UART, one lock), the device token, the clock and the
 * log line. Everything decided lives in ../../core; these files only move bytes. */
#ifndef IRA_BOARD_H
#define IRA_BOARD_H

#include <stdbool.h>
#include <stdint.h>

#include "ira_modem_a76xx.h"

extern const ira_at_io_t g_at;      /* the A7670E */
extern char g_token[96];             /* the device token from pairing; never printed */
int64_t board_now_ms(void);
/* The modem is one UART: whoever talks holds this (a send can take a minute on a weak signal). */
void board_modem_lock(void);
void board_modem_unlock(void);
/* Raw bytes from the modem, for HTTPREAD's binary answer (ira_a76xx_get). */
int board_uart_read_bytes(void *ctx, uint8_t *buf, size_t n, int timeout_ms);
/* The amplifier: a beep pattern (count) at once, or a WAV's samples. */
void board_beep(int count);
/* A line on the console in the development profile; nothing in the release profile. */
void board_log(const char *fmt, ...);

/* Tasks started by app_main once the modem and token are known. */
void audio_start(void);     /* audio_board.c: Talk button, capture, upload, playback, beeps */
void hr_start(void *i2c_bus); /* hr_board.c: the MAX32664, heart rate only */
void ota_start(void);       /* ota_board.c: the hourly update check; fail closed without a verifier */

#endif
