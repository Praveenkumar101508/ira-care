idf_component_register(
    SRCS "main.c"
         "../../core/ira_fall_model.c"
         "../../core/ira_fall_detector.c"
         "../../core/ira_alert.c"
         "../../core/ira_modem_a76xx.c"
         "../../core/ira_imu_lsm6dsox.c"
         "../../core/ira_device.c"
    INCLUDE_DIRS "." "../../core"
    REQUIRES driver esp_timer nvs_flash esp_system)
