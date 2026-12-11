/* IRA CARE bench prototype: board glue for an ESP32-S3 development board with an LSM6DSOX IMU on
 * I2C, a SIMCom A7670E LTE Cat-1 module on a UART, an SOS button and a buzzer. Everything the
 * device decides is in ../../core and tested on the host (tests/); this file only moves bytes.
 *
 * Audio (audio_board.c), heart rate (hr_board.c) and signed updates (ota_board.c) are in their own
 * files, sharing the modem through board.h.
 *
 * Serial output (USB, development profile only): "imu,<ms>,<ax>,<ay>,<az>,<gx>,<gy>,<gz>" per 50 Hz
 * row when IRA_STREAM_IMU is on, "rate,<hz>,<max gap ms>,<gaps over 40 ms>" every 60 s, and
 * "event,..." lines for falls, button presses and sends. No personal data is printed; the device
 * token never is, nor a recording. The release profile has no console at all. */
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/uart.h"
#include "esp_mac.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"

#include <stdarg.h>

#include "board.h"
#include "ira_device.h"
#include "ira_fall_model.h"
#include "ira_modem_a76xx.h"

#define MODEM_UART UART_NUM_1

static i2c_master_dev_handle_t s_imu;
char g_token[96];
#define s_token g_token
static ira_device_t s_device;
static SemaphoreHandle_t s_lock;       /* guards s_device; never held during a network call */
static SemaphoreHandle_t s_modem_lock; /* one UART: the sender, audio, heart rate and OTA take turns */

static int64_t now_ms(void) { return esp_timer_get_time() / 1000; }
int64_t board_now_ms(void) { return now_ms(); }
void board_modem_lock(void) { xSemaphoreTake(s_modem_lock, portMAX_DELAY); }
void board_modem_unlock(void) { xSemaphoreGive(s_modem_lock); }

/* The console line. The release profile has no console (CONFIG_ESP_CONSOLE_NONE): printf goes
 * nowhere, and nothing here is ever a token or a recording. */
void board_log(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
    putchar('\n');
}

/* ---- I2C ---- */
static int i2c_read(void *ctx, uint8_t addr, uint8_t reg, uint8_t *data, int len) {
    (void)ctx; (void)addr;
    return i2c_master_transmit_receive(s_imu, &reg, 1, data, (size_t)len, 50) == ESP_OK ? 0 : -1;
}
static int i2c_write(void *ctx, uint8_t addr, uint8_t reg, uint8_t value) {
    (void)ctx; (void)addr;
    const uint8_t b[2] = {reg, value};
    return i2c_master_transmit(s_imu, b, 2, 50) == ESP_OK ? 0 : -1;
}

/* ---- modem UART ---- */
static int uart_write(void *ctx, const char *data, size_t len) {
    (void)ctx;
    return uart_write_bytes(MODEM_UART, data, len) == (int)len ? 0 : -1;
}
static int uart_read_line(void *ctx, char *buf, size_t cap, int timeout_ms) {
    (void)ctx;
    size_t n = 0;
    const int64_t deadline = now_ms() + timeout_ms;
    while (now_ms() < deadline) {
        uint8_t c;
        if (uart_read_bytes(MODEM_UART, &c, 1, pdMS_TO_TICKS(20)) != 1) continue;
        if (c == '\r') continue;
        if (c == '\n') { buf[n] = 0; return (int)n; }
        if (n + 1 < cap) buf[n++] = (char)c;
    }
    return -1;
}
int board_uart_read_bytes(void *ctx, uint8_t *buf, size_t n, int timeout_ms) {
    (void)ctx;
    size_t got = 0;
    const int64_t deadline = now_ms() + timeout_ms;
    while (got < n && now_ms() < deadline) {
        const int r = uart_read_bytes(MODEM_UART, buf + got, n - got, pdMS_TO_TICKS(20));
        if (r > 0) got += (size_t)r;
    }
    return got == n ? (int)n : -1;
}
const ira_at_io_t g_at = {uart_write, uart_read_line, NULL};
#define s_at g_at

static int post(void *ctx, const char *path, const char *key, const char *body) {
    (void)ctx;
    int status = 0;
    if (!CONFIG_IRA_BASE_URL[0]) return 0;
    board_modem_lock();
    const ira_modem_result_t r = ira_a76xx_post(&s_at, CONFIG_IRA_BASE_URL, path, s_token, key, body, &status, NULL, 0);
    board_modem_unlock();
    printf("event,send,%s,%s,modem=%d,status=%d\n", path, key, (int)r, status);
    return r == IRA_MODEM_OK ? status : 0;
}

/* The sender: takes the due alert under the lock, sends it without the lock (a send can take up to a
 * minute on a weak signal), then reports the result under the lock. Sampling never waits for it. */
static void sender_task(void *arg) {
    (void)arg;
    for (;;) {
        ira_alert_t a;
        xSemaphoreTake(s_lock, portMAX_DELAY);
        const bool due = ira_outbox_next(&s_device.outbox, now_ms(), &a);
        xSemaphoreGive(s_lock);
        if (!due) { vTaskDelay(pdMS_TO_TICKS(100)); continue; }
        const int status = post(NULL, a.path, a.key, a.body);
        xSemaphoreTake(s_lock, portMAX_DELAY);
        ira_outbox_result(&s_device.outbox, a.key, status, now_ms());
        xSemaphoreGive(s_lock);
    }
}

/* ---- buzzer and stream ---- */
/* The buzzer runs in its own task so a pattern never delays a sample. */
static QueueHandle_t s_buzz_q;
/* The buzzer and the amplifier's beeps both start at once: a fall or help line never waits for the
 * network (the spoken version, if any, comes after). */
static void buzz(void *ctx, int pattern) {
    (void)ctx;
    xQueueSend(s_buzz_q, &pattern, 0);
    board_beep(pattern);
}
static void buzzer_task(void *arg) {
    (void)arg;
    int pattern;
    for (;;) {
        if (xQueueReceive(s_buzz_q, &pattern, portMAX_DELAY) != pdTRUE) continue;
        for (int i = 0; i < pattern; i++) {
            gpio_set_level(CONFIG_IRA_PIN_BUZZER, 1);
            vTaskDelay(pdMS_TO_TICKS(150));
            gpio_set_level(CONFIG_IRA_PIN_BUZZER, 0);
            vTaskDelay(pdMS_TO_TICKS(100));
        }
    }
}
static void stream(void *ctx, int64_t at_ms, const ira_imu_reading_t *r) {
    (void)ctx;
#if CONFIG_IRA_STREAM_IMU
    printf("imu,%lld,%.4f,%.4f,%.4f,%.2f,%.2f,%.2f\n", (long long)at_ms, r->ax, r->ay, r->az, r->gx, r->gy, r->gz);
#else
    (void)at_ms; (void)r;
#endif
}

/* ---- the device token: kept in flash, from pairing once ---- */
static bool load_or_pair(void) {
    nvs_handle_t h;
    if (nvs_open("ira", NVS_READWRITE, &h) != ESP_OK) return false;
    size_t len = sizeof s_token;
    if (nvs_get_str(h, "token", s_token, &len) == ESP_OK && s_token[0]) { nvs_close(h); return true; }
    if (!CONFIG_IRA_PAIRING_CODE[0]) { nvs_close(h); return false; }
    char body[96], resp[512];
    snprintf(body, sizeof body, "{\"pairing_code\":\"%s\",\"app_version\":\"bench-0.1\"}", CONFIG_IRA_PAIRING_CODE);
    int status = 0;
    const ira_modem_result_t r = ira_a76xx_post(&s_at, CONFIG_IRA_BASE_URL, "/api/v1/care/devices/pair", "", "", body,
                                                &status, resp, sizeof resp);
    printf("event,pair,modem=%d,status=%d\n", (int)r, status);
    bool ok = r == IRA_MODEM_OK && status >= 200 && status < 300 && ira_json_string(resp, "device_token", s_token, sizeof s_token);
    if (ok) ok = nvs_set_str(h, "token", s_token) == ESP_OK && nvs_commit(h) == ESP_OK;
    nvs_close(h);
    return ok;
}

static uint32_t next_boot(void) {
    nvs_handle_t h;
    uint32_t boot = 0;
    if (nvs_open("ira", NVS_READWRITE, &h) != ESP_OK) return 0;
    nvs_get_u32(h, "boot", &boot);
    boot++;
    nvs_set_u32(h, "boot", boot);
    nvs_commit(h);
    nvs_close(h);
    return boot;
}

void app_main(void) {
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        nvs_flash_init();
    }

    gpio_config_t out = {.pin_bit_mask = 1ULL << CONFIG_IRA_PIN_BUZZER, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&out);
    gpio_config_t in = {.pin_bit_mask = 1ULL << CONFIG_IRA_PIN_BUTTON, .mode = GPIO_MODE_INPUT,
                        .pull_up_en = GPIO_PULLUP_ENABLE};
    gpio_config(&in);

    i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0, .sda_io_num = CONFIG_IRA_PIN_I2C_SDA, .scl_io_num = CONFIG_IRA_PIN_I2C_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7, .flags.enable_internal_pullup = true,
    };
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&bus_cfg, &bus));
    i2c_device_config_t dev_cfg = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = LSM6DSOX_ADDR_LOW,
                                   .scl_speed_hz = 400000};
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &dev_cfg, &s_imu));
    const ira_i2c_t imu = {i2c_read, i2c_write, NULL, LSM6DSOX_ADDR_LOW};
    const bool imu_ok = ira_lsm6dsox_init(&imu);
    printf("event,imu,%s\n", imu_ok ? "ok" : "missing");

    const uart_config_t uc = {.baud_rate = 115200, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE,
                              .stop_bits = UART_STOP_BITS_1, .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
                              .source_clk = UART_SCLK_DEFAULT};
    ESP_ERROR_CHECK(uart_driver_install(MODEM_UART, 4096, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(MODEM_UART, &uc));
    ESP_ERROR_CHECK(uart_set_pin(MODEM_UART, CONFIG_IRA_PIN_MODEM_TX, CONFIG_IRA_PIN_MODEM_RX, UART_PIN_NO_CHANGE,
                                 UART_PIN_NO_CHANGE));
    printf("event,modem,%d\n", (int)ira_a76xx_ready(&s_at));
    printf("event,paired,%s\n", load_or_pair() ? "yes" : "no");
    printf("event,model,%s\n", ira_fall_model_sha256());

    uint8_t mac[6] = {0};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    ira_device_config_t cfg = {.post = post, .buzz = buzz, .stream = stream, .boot = next_boot()};
    snprintf(cfg.device_id, sizeof cfg.device_id, "bench%02x%02x%02x", mac[3], mac[4], mac[5]);
    s_lock = xSemaphoreCreateMutex();
    s_modem_lock = xSemaphoreCreateMutex();
    s_buzz_q = xQueueCreate(4, sizeof(int));
    ira_device_init(&s_device, &cfg, ira_fall_probability);
    xTaskCreate(sender_task, "ira_send", 8192, NULL, 4, NULL);
    xTaskCreate(buzzer_task, "ira_buzz", 2048, NULL, 3, NULL);
    audio_start();
    hr_start(bus);
    ota_start();

    int64_t next_rate = now_ms() + 60000;
    bool was_down = false;
    for (;;) {
        ira_imu_reading_t r;
        if (imu_ok && ira_lsm6dsox_read(&imu, &r)) {
            const uint32_t before = s_device.falls_raised;
            xSemaphoreTake(s_lock, portMAX_DELAY);
            ira_device_sample(&s_device, now_ms(), &r);
            xSemaphoreGive(s_lock);
            if (s_device.falls_raised != before)
                printf("event,fall,p=%.3f\n", (double)s_device.detector.last_probability);
        }
        const bool down = gpio_get_level(CONFIG_IRA_PIN_BUTTON) == 0;
        if (down != was_down) {
            xSemaphoreTake(s_lock, portMAX_DELAY);
            ira_device_button(&s_device, now_ms(), down);
            xSemaphoreGive(s_lock);
            printf("event,button,%s\n", down ? "down" : "up");
            was_down = down;
        }
        const int64_t t = now_ms();
        if (t >= next_rate) {
            printf("rate,%.2f,%lld,%lu\n", ira_rate_hz(&s_device.rate), (long long)s_device.rate.max_gap_ms,
                   (unsigned long)s_device.rate.gaps_over_40ms);
            xSemaphoreTake(s_lock, portMAX_DELAY);
            ira_rate_init(&s_device.rate);
            xSemaphoreGive(s_lock);
            next_rate = t + 60000;
        }
        vTaskDelay(1); /* 1 ms at CONFIG_FREERTOS_HZ=1000: the IMU's 104 Hz is polled about ten times per sample */
    }
}
