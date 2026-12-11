/* Heart rate from the MAX32664 hub (heart rate only; the SpO2 bytes are never read: ira_ppg_max32664.c).
 * The hub is put into application mode with its RSTN and MFIO pins, then read once a second; one
 * usable reading per CONFIG_IRA_HR_UPLOAD_S goes to POST /devices/me/report, the way the watch sends
 * heart rate, stamped with the modem's clock. */
#include <string.h>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "board.h"
#include "ira_ppg_max32664.h"

static i2c_master_dev_handle_t s_hub;

static int hub_write(void *ctx, const uint8_t *d, size_t n) { (void)ctx; return i2c_master_transmit(s_hub, d, n, 50) == ESP_OK ? 0 : -1; }
static int hub_read(void *ctx, uint8_t *d, size_t n) { (void)ctx; return i2c_master_receive(s_hub, d, n, 50) == ESP_OK ? 0 : -1; }
static void hub_delay(void *ctx, int ms) { (void)ctx; vTaskDelay(pdMS_TO_TICKS(ms)); }
static const ira_hub_bus_t s_bus = {hub_write, hub_read, hub_delay, NULL};

/* Application mode: RSTN low, MFIO high, 10 ms, RSTN high, then the hub boots in about a second
 * (BENCH-CHECK: the timings are the user guide's). */
static void hub_reset_to_app(void) {
    gpio_config_t out = {.pin_bit_mask = (1ULL << CONFIG_IRA_PIN_HUB_RSTN) | (1ULL << CONFIG_IRA_PIN_HUB_MFIO), .mode = GPIO_MODE_OUTPUT};
    gpio_config(&out);
    gpio_set_level(CONFIG_IRA_PIN_HUB_RSTN, 0);
    gpio_set_level(CONFIG_IRA_PIN_HUB_MFIO, 1);
    vTaskDelay(pdMS_TO_TICKS(10));
    gpio_set_level(CONFIG_IRA_PIN_HUB_RSTN, 1);
    vTaskDelay(pdMS_TO_TICKS(1000));
    gpio_config_t in = {.pin_bit_mask = 1ULL << CONFIG_IRA_PIN_HUB_MFIO, .mode = GPIO_MODE_INPUT};
    gpio_config(&in);
}

static void hr_task(void *arg) {
    (void)arg;
    hub_reset_to_app();
    const bool ok = ira_max32664_begin(&s_bus);
    board_log("event,hr,%s", ok ? "ok" : "missing");
    if (!ok) vTaskDelete(NULL);
    int64_t next_upload = board_now_ms() + CONFIG_IRA_HR_UPLOAD_S * 1000;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(1000));
        ira_hr_reading_t r;
        if (!ira_max32664_read(&s_bus, &r) || !ira_hr_usable(&r)) continue;
        if (board_now_ms() < next_upload || !CONFIG_IRA_BASE_URL[0]) continue;
        char cclk[64], iso[32], body[200];
        board_modem_lock();
        const bool stamped = ira_a76xx_clock(&g_at, cclk, sizeof cclk) && ira_cclk_to_iso(cclk, iso);
        int status = 0;
        ira_modem_result_t m = IRA_MODEM_BAD_INPUT;
        if (stamped && ira_hr_report_body(body, sizeof body, r.bpm, iso))
            m = ira_a76xx_post(&g_at, CONFIG_IRA_BASE_URL, IRA_PATH_REPORT, g_token, "", body, &status, NULL, 0);
        board_modem_unlock();
        board_log("event,hr_send,bpm=%.1f,conf=%u,modem=%d,status=%d", (double)r.bpm, r.confidence, (int)m, status);
        next_upload = board_now_ms() + CONFIG_IRA_HR_UPLOAD_S * 1000;
    }
}

void hr_start(void *i2c_bus) {
    i2c_device_config_t cfg = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = IRA_MAX32664_ADDR, .scl_speed_hz = 400000};
    if (i2c_master_bus_add_device((i2c_master_bus_handle_t)i2c_bus, &cfg, &s_hub) != ESP_OK) { board_log("event,hr,no bus"); return; }
    xTaskCreate(hr_task, "ira_hr", 6144, NULL, 2, NULL);
}
