-- Rollback of 129_care_escalation_and_contacts.sql. Refuses while any alert carries one of the
-- reserved kinds, because the 114 kind list could not hold it. Verification and test messages
-- are dropped with their table (they are not alerts and hold no words of the person's); the
-- member columns go back to unknown, so every contact reads as unverified after a re-apply.
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM care_alerts WHERE kind NOT IN (
        'help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired');
    IF n > 0 THEN RAISE EXCEPTION 'Refusing rollback: % alert row(s) carry a kind the 114 list does not hold.', n; END IF;
END $$;
DROP TABLE IF EXISTS care_contact_messages;
ALTER TABLE care_circle_members
    DROP COLUMN IF EXISTS verified_at,
    DROP COLUMN IF EXISTS verification_code_hash,
    DROP COLUMN IF EXISTS verification_sent_at,
    DROP COLUMN IF EXISTS last_test_alert_at,
    DROP COLUMN IF EXISTS consecutive_failures,
    DROP COLUMN IF EXISTS flagged_reason;
ALTER TABLE care_safety_settings
    DROP COLUMN IF EXISTS ack_wait_tier2_minutes,
    DROP COLUMN IF EXISTS ack_wait_tier3_minutes,
    DROP COLUMN IF EXISTS test_alert_every_days;
ALTER TABLE care_alerts DROP CONSTRAINT care_alerts_kind_check;
ALTER TABLE care_alerts ADD CONSTRAINT care_alerts_kind_check
    CHECK (kind IN ('help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired'));
COMMIT;
