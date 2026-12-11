/* The release profile (firmware/esp32/sdkconfig.release) has secure boot, flash encryption,
 * anti-rollback and encrypted NVS on, and the console and JTAG off; the development profile
 * (sdkconfig.defaults) keeps the console. Read from the files, so a change to either is a change
 * to this test. The signing key the release profile names must be a path .gitignore refuses. */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "check.h"

static char *slurp(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    const long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *buf = malloc((size_t)n + 1);
    if (fread(buf, 1, (size_t)n, f) != (size_t)n) { free(buf); fclose(f); return NULL; }
    buf[n] = 0;
    fclose(f);
    return buf;
}

/* True when the file holds the line exactly (CONFIG_X=y, not CONFIG_X_Y=y). */
static bool has_line(const char *text, const char *line) {
    const char *p = text;
    const size_t n = strlen(line);
    while ((p = strstr(p, line)) != NULL) {
        if ((p == text || p[-1] == '\n') && (p[n] == '\n' || p[n] == '\r' || p[n] == 0)) return true;
        p += n;
    }
    return false;
}

int main(int argc, char **argv) {
    if (argc < 4) { fprintf(stderr, "usage: test_release_profile sdkconfig.defaults sdkconfig.release .gitignore\n"); return 2; }
    char *dev = slurp(argv[1]), *rel = slurp(argv[2]), *ignore = slurp(argv[3]);
    CHECK(dev && rel && ignore);
    if (!dev || !rel || !ignore) return 1;

    /* secure boot V2 and signed binaries */
    CHECK(has_line(rel, "CONFIG_SECURE_BOOT=y"));
    CHECK(has_line(rel, "CONFIG_SECURE_BOOT_V2_ENABLED=y"));
    CHECK(has_line(rel, "CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES=y"));
    CHECK(has_line(rel, "CONFIG_SECURE_BOOT_SIGNING_KEY=\"secure_boot_signing_key.pem\""));
    CHECK(has_line(ignore, "*.pem"));            /* the key's path is one git refuses */
    CHECK(!has_line(rel, "CONFIG_SECURE_BOOT_ALLOW_JTAG=y"));
    CHECK(!has_line(rel, "CONFIG_SECURE_BOOT_INSECURE=y"));
    CHECK(!has_line(rel, "CONFIG_SECURE_BOOT_ALLOW_ROM_BASIC=y"));
    /* flash encryption in release mode (the development mode would leave the key readable) */
    CHECK(has_line(rel, "CONFIG_SECURE_FLASH_ENC_ENABLED=y"));
    CHECK(has_line(rel, "CONFIG_SECURE_FLASH_ENCRYPTION_MODE_RELEASE=y"));
    CHECK(!has_line(rel, "CONFIG_SECURE_FLASH_ENCRYPTION_MODE_DEVELOPMENT=y"));
    CHECK(!has_line(rel, "CONFIG_SECURE_FLASH_UART_BOOTLOADER_ALLOW_ENC=y"));
    CHECK(!has_line(rel, "CONFIG_SECURE_FLASH_UART_BOOTLOADER_ALLOW_DEC=y"));
    /* the UART download mode becomes secure download mode, not left open and not burnt away */
    CHECK(has_line(rel, "CONFIG_SECURE_ENABLE_SECURE_ROM_DL_MODE=y"));
    CHECK(!has_line(rel, "CONFIG_SECURE_DISABLE_ROM_DL_MODE=y"));
    /* anti-rollback and the rollback test after an update */
    CHECK(has_line(rel, "CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK=y"));
    CHECK(has_line(rel, "CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y"));
    /* the device token lives in encrypted NVS */
    CHECK(has_line(rel, "CONFIG_NVS_ENCRYPTION=y"));
    /* no console in the release profile; the development profile keeps the USB serial console */
    CHECK(has_line(rel, "CONFIG_ESP_CONSOLE_NONE=y"));
    CHECK(!has_line(rel, "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y"));
    CHECK(!has_line(rel, "CONFIG_ESP_CONSOLE_UART_DEFAULT=y"));
    CHECK(has_line(rel, "CONFIG_IRA_STREAM_IMU=n"));
    CHECK(has_line(rel, "CONFIG_LOG_DEFAULT_LEVEL_NONE=y"));
    CHECK(has_line(dev, "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y"));
    CHECK(!has_line(dev, "CONFIG_SECURE_BOOT=y"));
    CHECK(!has_line(dev, "CONFIG_SECURE_FLASH_ENC_ENABLED=y"));
    /* both profiles share the OTA partition table */
    CHECK(has_line(dev, "CONFIG_PARTITION_TABLE_CUSTOM=y"));
    CHECK(has_line(dev, "CONFIG_PARTITION_TABLE_CUSTOM_FILENAME=\"partitions.txt\""));
    /* no address, pairing code or token in either profile */
    CHECK(strstr(dev, "CONFIG_IRA_BASE_URL=\"https") == NULL && strstr(rel, "CONFIG_IRA_BASE_URL=\"https") == NULL);
    CHECK(strstr(dev, "CONFIG_IRA_PAIRING_CODE=\"") == NULL && strstr(rel, "CONFIG_IRA_PAIRING_CODE=\"") == NULL);
    free(dev); free(rel); free(ignore);
    CHECK_DONE("test_release_profile");
}
