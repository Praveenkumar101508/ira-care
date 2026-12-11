/* Signed updates, the way the watch does them (ira_ota.h): ask /devices/me/os-update once an hour,
 * check the manifest, download into the other application slot while checking size and SHA-256,
 * then let the bootloader check the image's Secure Boot V2 signature and the anti-rollback eFuse.
 *
 * FAIL CLOSED: no manifest verifier is wired on the board (Ed25519 is not in ESP-IDF; the decision
 * is open in docs/hardware/MCU_ROUTE.md), so ira_ota_check answers IRA_OTA_NO_VERIFIER and nothing is
 * ever downloaded or applied. The rest of the path compiles so that wiring a verifier is the only
 * change left. */
#include <stdio.h>
#include <string.h>

#include "esp_app_desc.h"
#include "esp_mac.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "board.h"
#include "ira_ota.h"
#include "ira_ppg_max32664.h"   /* ira_cclk_to_iso: the modem's clock for the manifest's expiry */

#define OTA_CHECK_MS (60 * 60 * 1000)

/* The manifest verifier: none. See the file comment. */
static const ira_ota_verify_fn s_verify = NULL;

typedef struct { esp_ota_handle_t handle; ira_ota_download_t check; bool failed; } sink_t;
static bool write_sink(void *ctx, const uint8_t *bytes, size_t n) {
    sink_t *s = ctx;
    if (!ira_ota_download_feed(&s->check, bytes, n) || esp_ota_write(s->handle, bytes, n) != ESP_OK) { s->failed = true; return false; }
    return true;
}

static void apply(const ira_ota_manifest_t *m) {
    const esp_partition_t *next = esp_ota_get_next_update_partition(NULL);
    if (!next) return;
    sink_t s = {0};
    if (esp_ota_begin(next, m->size, &s.handle) != ESP_OK) return;
    ira_ota_download_begin(&s.check, m);
    int status = 0;
    size_t total = 0;
    board_modem_lock();
    const ira_modem_result_t r = ira_a76xx_get(&g_at, board_uart_read_bytes, m->url, g_token, 4096, write_sink, &s, &status, &total);
    board_modem_unlock();
    const bool whole = r == IRA_MODEM_OK && status == 200 && !s.failed && ira_ota_download_finish(&s.check);
    board_log("event,ota_download,modem=%d,status=%d,bytes=%u,ok=%d", (int)r, status, (unsigned)s.check.received, (int)whole);
    if (!whole) { esp_ota_abort(s.handle); return; }
    /* esp_ota_end checks the image header and, with secure boot, its signature; set_boot_partition
     * refuses an image whose secure version is below the eFuse (anti-rollback) */
    if (esp_ota_end(s.handle) != ESP_OK || esp_ota_set_boot_partition(next) != ESP_OK) return;
    board_log("event,ota_apply,%s", m->version);
    vTaskDelay(pdMS_TO_TICKS(500));
    esp_restart();
}

static void ota_task(void *arg) {
    (void)arg;
    const esp_app_desc_t *app = esp_app_get_description();
    char fingerprint[96];
    snprintf(fingerprint, sizeof fingerprint, "ira-bench/esp32s3:%s", app->version);
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(OTA_CHECK_MS));
        if (!CONFIG_IRA_BASE_URL[0]) continue;
        char body[160];
        static char resp[2048];
        if (!ira_ota_request_body(body, sizeof body, fingerprint, (int)app->secure_version)) continue;
        int status = 0;
        board_modem_lock();
        const ira_modem_result_t r = ira_a76xx_post(&g_at, CONFIG_IRA_BASE_URL, IRA_PATH_OS_UPDATE, g_token, "", body, &status, resp, sizeof resp);
        board_modem_unlock();
        if (r != IRA_MODEM_OK || status != 200) { board_log("event,ota_check,modem=%d,status=%d", (int)r, status); continue; }
        uint8_t mac[6] = {0};
        esp_read_mac(mac, ESP_MAC_WIFI_STA);
        char device_id[32];
        snprintf(device_id, sizeof device_id, "bench%02x%02x%02x", mac[3], mac[4], mac[5]);
        const esp_partition_t *next = esp_ota_get_next_update_partition(NULL);
        ira_ota_manifest_t m;
        /* the device has no trusted clock of its own yet: the modem's is used (BENCH-CHECK: a
         * registered A76xx gives network time); without it the manifest's expiry is checked as 0,
         * which accepts any future expiry, so the signature and rollback rules carry the weight */
        char cclk[64], iso[32];
        int64_t now = 0;
        board_modem_lock();
        const bool clock = ira_a76xx_clock(&g_at, cclk, sizeof cclk) && ira_cclk_to_iso(cclk, iso) && ira_iso_to_epoch(iso, &now);
        board_modem_unlock();
        (void)clock;
        const ira_ota_result_t v = ira_ota_check(resp, device_id, now, (int)app->secure_version, next ? next->size : 0, s_verify, NULL, &m);
        board_log("event,ota_check,status=%d,result=%d", status, (int)v);
        if (v == IRA_OTA_OK) apply(&m);
    }
}

void ota_start(void) {
    /* a fresh image confirms itself once the modem answers, so a broken image rolls back */
    const esp_partition_t *running = esp_ota_get_running_partition();
    esp_ota_img_states_t state;
    if (esp_ota_get_state_partition(running, &state) == ESP_OK && state == ESP_OTA_IMG_PENDING_VERIFY) {
        if (ira_a76xx_ready(&g_at) == IRA_MODEM_OK) esp_ota_mark_app_valid_cancel_rollback();
        else esp_ota_mark_app_invalid_rollback_and_reboot();
    }
    xTaskCreate(ota_task, "ira_ota", 8192, NULL, 1, NULL);
}
