-- Rollback of 127_care_offline_alerts.sql. The settings go back to their pre-127 defaults and the
-- device columns hold only the watch's last report, which the next sync would send again. Alerts of
-- the four new kinds are kept as 'manual' (the way 114's rollback kept 'watch_unpaired'): their
-- details still say what was observed, and an open one still needs a person to close it.
-- The reserved kinds are shared with the other safety-audit migrations (127 to 136) so their order of application does not matter:
-- this restores the 114 list, as every one of those down-migrations does.
BEGIN;
UPDATE care_alerts SET kind = 'manual'
 WHERE kind IN ('watch_offline', 'low_battery_warning', 'connectivity_failure', 'fleet_offline');
ALTER TABLE care_alerts DROP CONSTRAINT care_alerts_kind_check;
ALTER TABLE care_alerts ADD CONSTRAINT care_alerts_kind_check
    CHECK (kind IN ('help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired'));
ALTER TABLE care_devices
    DROP COLUMN IF EXISTS charging,
    DROP COLUMN IF EXISTS network,
    DROP COLUMN IF EXISTS sim_state,
    DROP COLUMN IF EXISTS connectivity_lost_at;
ALTER TABLE care_safety_settings
    DROP COLUMN IF EXISTS offline_alert_minutes,
    DROP COLUMN IF EXISTS offline_alert_severity,
    DROP COLUMN IF EXISTS auto_resolve_offline,
    DROP COLUMN IF EXISTS battery_warn_percent,
    DROP COLUMN IF EXISTS battery_alert_severity,
    DROP COLUMN IF EXISTS connectivity_alert_minutes;
COMMIT;
