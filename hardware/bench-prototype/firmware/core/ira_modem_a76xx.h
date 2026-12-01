/* HTTPS POST through a SIMCom A76xx LTE Cat-1 module (A7670E: LTE bands 1, 3, 5, 7, 8, 20, which
 * cover the UK networks) with its built-in HTTP(S) stack, driven by AT commands over a UART.
 *
 * The command set follows SIMCom's "A76XX Series AT Command Manual" (HTTP(S) chapter: HTTPINIT,
 * HTTPPARA, HTTPDATA, HTTPACTION, HTTPTERM). Two details are written as that manual describes them
 * and are marked BENCH-CHECK until the bench run confirms them on the module's own firmware:
 * custom headers through HTTPPARA "USERDATA" (separated by the two characters \r\n), and HTTPS
 * through the default SSL context for an https:// URL.
 *
 * The transport is two callbacks, so the same code runs on the board (a UART) and in the host
 * tests (a scripted fake modem). */
#ifndef IRA_MODEM_A76XX_H
#define IRA_MODEM_A76XX_H

#include <stdbool.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    /* Write bytes to the module. Returns 0 on success. */
    int (*write)(void *ctx, const char *data, size_t len);
    /* Read one line (without \r\n) or a prompt ">" within timeout_ms. Returns its length, or -1 on
     * timeout. Empty lines are skipped by the caller. */
    int (*read_line)(void *ctx, char *buf, size_t cap, int timeout_ms);
    void *ctx;
} ira_at_io_t;

typedef enum {
    IRA_MODEM_OK = 0,
    IRA_MODEM_NO_ANSWER,      /* the module did not answer AT */
    IRA_MODEM_NOT_REGISTERED, /* no LTE registration (home or roaming) */
    IRA_MODEM_ERROR,          /* a command answered ERROR */
    IRA_MODEM_TIMEOUT,        /* no HTTPACTION result in time */
    IRA_MODEM_BAD_INPUT,      /* a URL, header or body the module cannot be given safely */
} ira_modem_result_t;

/* True when the module answers and is registered on LTE (+CEREG: n,1 home or n,5 roaming). */
ira_modem_result_t ira_a76xx_ready(const ira_at_io_t *io);

/* POST a JSON body to base_url + path with the device token and idempotency key (both may be empty,
 * as for pairing, which has neither). On IRA_MODEM_OK, *http_status is the server's status code and,
 * when resp is given, the response body (truncated to resp_cap - 1) is read with HTTPREAD. The
 * session is always closed (HTTPTERM). */
ira_modem_result_t ira_a76xx_post(const ira_at_io_t *io, const char *base_url, const char *path, const char *token,
                                  const char *idempotency_key, const char *body, int *http_status,
                                  char *resp, size_t resp_cap);

/* The string value of "key" in a flat JSON object (no escapes needed for a token). False if absent. */
bool ira_json_string(const char *json, const char *key, char *out, size_t cap);

#ifdef __cplusplus
}
#endif
#endif
