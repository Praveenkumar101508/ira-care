idf_component_register(
    SRCS "main.c" "audio_board.c" "hr_board.c" "ota_board.c"
         "../../core/ira_fall_model.c"
         "../../core/ira_fall_detector.c"
         "../../core/ira_alert.c"
         "../../core/ira_modem_a76xx.c"
         "../../core/ira_imu_lsm6dsox.c"
         "../../core/ira_device.c"
         "../../core/ira_audio.c"
         "../../core/ira_ppg_max32664.c"
         "../../core/ira_sha256.c"
         "../../core/ira_ota.c"
    INCLUDE_DIRS "." "../../core"
    REQUIRES driver esp_timer nvs_flash esp_system app_update esp_app_format)
