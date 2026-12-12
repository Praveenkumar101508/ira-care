-- Rollback of 128_care_fall_follow_up_inactivity_knock.sql. Refuses while any alert of this
-- migration's kinds is still unresolved: closing one silently would hide an inactivity alert or a
-- fall follow-up that is being dealt with. Resolved ones are kept as 'manual' with their details
-- unchanged (the details still say what was observed). The watch's knock reports are removed:
-- that event kind no longer exists after rollback, and a re-sent one is a fresh notice.
-- The kind CHECK goes back to the list of migration 114.
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM care_alerts
     WHERE kind IN ('fall_answered_ok', 'inactivity', 'watch_knock')
       AND status IN ('asking', 'open', 'escalating', 'acknowledged');
    IF n > 0 THEN RAISE EXCEPTION 'Refusing rollback: % unresolved alert row(s) of the new kinds exist.', n; END IF;
END $$;
UPDATE care_alerts SET kind = 'manual' WHERE kind IN ('fall_answered_ok', 'inactivity', 'watch_knock');
ALTER TABLE care_alerts DROP CONSTRAINT care_alerts_kind_check;
ALTER TABLE care_alerts ADD CONSTRAINT care_alerts_kind_check
    CHECK (kind IN ('help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired'));
DELETE FROM care_device_events WHERE kind = 'impact_off_wrist';
ALTER TABLE care_device_events DROP CONSTRAINT care_device_events_kind_check;
ALTER TABLE care_device_events ADD CONSTRAINT care_device_events_kind_check
    CHECK (kind IN ('help', 'fall_started', 'fall_ok', 'checkin_answer', 'checkin_missed'));
ALTER TABLE care_safety_settings
    DROP COLUMN IF EXISTS fall_follow_up_minutes,
    DROP COLUMN IF EXISTS inactivity_alert_minutes,
    DROP COLUMN IF EXISTS night_inactivity_alert_minutes;
COMMIT;
