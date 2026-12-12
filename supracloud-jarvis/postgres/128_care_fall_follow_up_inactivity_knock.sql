-- =============================================================================
-- 128_care_fall_follow_up_inactivity_knock.sql — IRA CARE: a fall answered "I'm OK" is followed
-- up, an inactivity safety net, and a watch knocked while off the wrist (safety audit R23, R20,
-- R12; D-155)
--
--   care_safety_settings
--     fall_follow_up_minutes          minutes after "I'm OK" to a fall before the safety
--                                     question "are you still OK after your fall earlier?" is
--                                     asked (default 10; 1 to 120). The follow-up is an asking
--                                     alert of the existing kind 'suspected_fall' (details.source
--                                     = 'fall_follow_up'), so no new kind is needed for it.
--     inactivity_alert_minutes        no movement for this long, by day, while the watch is on
--                                     the wrist and in touch, opens an `inactivity` alert
--                                     (urgent; default 180; 30 to 1440)
--     night_inactivity_alert_minutes  the same in quiet hours; 0 = off (the default: at night no
--                                     movement raises nothing, D-026), else 30 to 1440
--
--   care_alerts.kind  + 'fall_answered_ok'  notice: the person said they were OK after a fall;
--                                           the circle is told once and asked to check later
--                     + 'inactivity'        urgent: no movement for longer than the setting
--                     + 'watch_knock'       notice: a hard knock while the watch was off the wrist;
--                                           never a fall
--
--   care_device_events.kind + 'impact_off_wrist'   the watch's idempotent report of the knock
--
-- No new table, so no new RLS. Rollback: rollback/128_care_fall_follow_up_inactivity_knock_down.sql
-- =============================================================================

BEGIN;

ALTER TABLE care_safety_settings
    ADD COLUMN IF NOT EXISTS fall_follow_up_minutes INTEGER NOT NULL DEFAULT 10
        CHECK (fall_follow_up_minutes BETWEEN 1 AND 120),
    ADD COLUMN IF NOT EXISTS inactivity_alert_minutes INTEGER NOT NULL DEFAULT 180
        CHECK (inactivity_alert_minutes BETWEEN 30 AND 1440),
    ADD COLUMN IF NOT EXISTS night_inactivity_alert_minutes INTEGER NOT NULL DEFAULT 0
        CHECK (night_inactivity_alert_minutes = 0 OR night_inactivity_alert_minutes BETWEEN 30 AND 1440);

-- The reserved kinds are shared with the other safety-audit migrations (127 to 136) so their order of application does not matter.
ALTER TABLE care_alerts DROP CONSTRAINT care_alerts_kind_check;
ALTER TABLE care_alerts ADD CONSTRAINT care_alerts_kind_check
    CHECK (kind IN ('help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired',
        'watch_offline', 'low_battery_warning', 'connectivity_failure', 'fleet_offline',
        'fall_answered_ok', 'inactivity', 'watch_knock', 'sos_test_failed', 'consent_withdrawn',
        'contact_test', 'model_unreachable', 'help_cancelled'));

ALTER TABLE care_device_events DROP CONSTRAINT care_device_events_kind_check;
ALTER TABLE care_device_events ADD CONSTRAINT care_device_events_kind_check
    CHECK (kind IN ('help', 'fall_started', 'fall_ok', 'checkin_answer', 'checkin_missed', 'impact_off_wrist'));

COMMIT;
