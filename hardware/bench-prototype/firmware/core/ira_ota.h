/* Signed over-the-air updates, the way the watch's own OS update works (care/ota.py, D-121): the
 * device asks POST /devices/me/os-update with its build fingerprint and rollback index; the server
 * answers a manifest (canonical JSON) and a signature over those exact bytes. The device:
 *
 *   1. checks the signature over the manifest bytes exactly as received (never re-serialised);
 *   2. checks the manifest is for this device, has not expired, and never lowers the rollback index;
 *   3. downloads the image and checks its SHA-256 and size against the manifest as the bytes arrive;
 *   4. hands the image to the bootloader, which checks the image's own Secure Boot V2 signature and
 *      the anti-rollback eFuse before it boots (ESP-IDF, docs/security/SIGNING_KEYS.md).
 *
 * Step 1 needs Ed25519, which ESP-IDF's mbedTLS does not provide. The check is a callback: the
 * host tests wire a test verifier, and the board build FAILS CLOSED with no verifier (no update is
 * applied). Wiring a real verifier on the board is an open decision (docs/hardware/MCU_ROUTE.md):
 * a component outside ESP-IDF, or a second signature scheme on the server. */
#ifndef IRA_OTA_H
#define IRA_OTA_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "ira_sha256.h"

#ifdef __cplusplus
extern "C" {
#endif

#define IRA_PATH_OS_UPDATE "/api/v1/care/devices/me/os-update"
#define IRA_OTA_URL_MAX 256
#define IRA_OTA_ID_MAX 64

/* True when sig (sig_len bytes) is a valid signature by the key key_id over msg. */
typedef bool (*ira_ota_verify_fn)(void *ctx, const uint8_t *msg, size_t msg_len, const uint8_t *sig, size_t sig_len,
                                  const char *key_id);

typedef struct {
    char release_id[IRA_OTA_ID_MAX];
    char version[IRA_OTA_ID_MAX];
    char build_fingerprint[128];
    int rollback_index;
    char url[IRA_OTA_URL_MAX];
    uint8_t sha256[32];
    uint32_t size;
    int64_t expires_at;   /* Unix seconds */
} ira_ota_manifest_t;

typedef enum {
    IRA_OTA_OK = 0,
    IRA_OTA_BAD_ENVELOPE,     /* the answer is not {manifest, signature, key_id, algorithm} */
    IRA_OTA_NO_VERIFIER,      /* no verifier is wired: fail closed */
    IRA_OTA_BAD_SIGNATURE,
    IRA_OTA_BAD_MANIFEST,     /* a field is missing or malformed */
    IRA_OTA_WRONG_DEVICE,
    IRA_OTA_EXPIRED,
    IRA_OTA_ROLLBACK,         /* the manifest would lower the rollback index */
    IRA_OTA_TOO_LARGE,        /* bigger than the OTA partition */
    IRA_OTA_NOT_HTTPS,
} ira_ota_result_t;

/* The request body for /devices/me/os-update. False if it does not fit. */
bool ira_ota_request_body(char *out, size_t cap, const char *build_fingerprint, int rollback_index);

/* Checks the server's answer (the whole response body) for this device. On IRA_OTA_OK, *m holds
 * what the download needs. verify may be NULL: then IRA_OTA_NO_VERIFIER, always. */
ira_ota_result_t ira_ota_check(const char *response, const char *device_id, int64_t now, int current_rollback_index,
                               uint32_t partition_size, ira_ota_verify_fn verify, void *verify_ctx,
                               ira_ota_manifest_t *m);

/* The download: feed the image bytes as they arrive; finish says whether size and digest match. */
typedef struct {
    ira_sha256_t sha;
    uint32_t received;
    uint32_t expected_size;
    uint8_t expected_sha[32];
    bool overrun;
} ira_ota_download_t;

void ira_ota_download_begin(ira_ota_download_t *d, const ira_ota_manifest_t *m);
/* False when the bytes go past the manifest's size (the download stops there). */
bool ira_ota_download_feed(ira_ota_download_t *d, const uint8_t *bytes, size_t n);
bool ira_ota_download_finish(ira_ota_download_t *d);

/* ISO 8601 "2026-12-11T14:05:09Z" or with +hh:mm, as Unix seconds. False if not that shape. */
bool ira_iso_to_epoch(const char *iso, int64_t *out);
/* Decodes standard base64 (with padding) into out; the decoded length, or -1. */
int ira_base64_decode(const char *in, uint8_t *out, size_t cap);
/* A JSON integer value by key (first occurrence). */
bool ira_json_int(const char *json, const char *key, long *out);

#ifdef __cplusplus
}
#endif
#endif
