-- Rollback of 139_care_sos_confirm_and_test.sql. The watch's idempotency records of a cancelled Help go
-- (they only stop a retry from recording twice). Test check-ins become 'custom' (their words and
-- outcome are kept); the two settings go. Alerts of kind 'help_cancelled' and 'sos_test_failed'
-- stay: 127 allows them.
BEGIN;
DELETE FROM care_device_events WHERE kind = 'help_cancelled';
ALTER TABLE care_device_events DROP CONSTRAINT care_device_events_kind_check;
ALTER TABLE care_device_events ADD CONSTRAINT care_device_events_kind_check
    CHECK (kind IN ('help', 'fall_started', 'fall_ok', 'checkin_answer', 'checkin_missed', 'impact_off_wrist'));
UPDATE care_checkins SET question_kind = 'custom' WHERE question_kind = 'sos_test';
ALTER TABLE care_checkins DROP CONSTRAINT care_checkins_question_kind_check;
ALTER TABLE care_checkins ADD CONSTRAINT care_checkins_question_kind_check
    CHECK (question_kind IN ('meal', 'medication', 'mood', 'pain', 'plans', 'wellbeing', 'custom',
                             'safety', 'morning', 'reminder', 'hydration'));
ALTER TABLE care_safety_settings
    DROP COLUMN IF EXISTS help_confirm_s,
    DROP COLUMN IF EXISTS sos_test_every_days;
COMMIT;
