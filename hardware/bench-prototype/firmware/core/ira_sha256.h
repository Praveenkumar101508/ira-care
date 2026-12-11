/* SHA-256 (FIPS 180-4), written here so the firmware core and the host tests share one
 * implementation with no library: the OTA image's digest is checked against the signed manifest
 * as the bytes arrive (ira_ota.c). On the board ESP-IDF's mbedTLS could do this; the core is
 * tested on the host, where there is no mbedTLS, so the few lines live here. */
#ifndef IRA_SHA256_H
#define IRA_SHA256_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t h[8];
    uint64_t length;
    uint8_t block[64];
    size_t fill;
} ira_sha256_t;

void ira_sha256_init(ira_sha256_t *s);
void ira_sha256_update(ira_sha256_t *s, const void *data, size_t len);
void ira_sha256_final(ira_sha256_t *s, uint8_t out[32]);
/* Lower-case hex of a digest, 64 characters and a terminator. */
void ira_sha256_hex(const uint8_t digest[32], char out[65]);

#ifdef __cplusplus
}
#endif
#endif
