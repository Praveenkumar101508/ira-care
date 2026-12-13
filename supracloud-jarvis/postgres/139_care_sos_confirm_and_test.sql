-- =============================================================================
-- 139_care_sos_confirm_and_test.sql — IRA CARE: "Do you need help?" after the Help button, and
-- the monthly Help-button test (safety audit R10 and R9; D-169)
--
--   care_safety_settings
--     help_confirm_s       seconds the watch asks "Do you need help?" after the Help button
--                          before it sends anyway (default 10, 0 to 30; 0 sends at once, as
--                          before). Silence never cancels: only "No, I'm fine" does, and that
--                          is recorded as a `help_cancelled` alert, already resolved, with who
--                          cancelled and when (care/sostest.py).
--     sos_test_every_days  how often the watch asks the person to press Help as a test
--                          (default 30, 0 to 365; 0 is off). A test that is not passed (missed,
--                          answered without pressing Help, or never collected by the watch) opens
--                          an `sos_test_failed` notice to the circle.
--   care_checkins.question_kind  + 'sos_test'
--   care_device_events.kind      + 'help_cancelled'   the watch's idempotent report of the No
--
-- The alert kinds 'help_cancelled' and 'sos_test_failed' were reserved by 127 and are already in
-- the care_alerts kind check. Additive columns with defaults and a widened check: no new table, so
-- no new RLS.
-- Rollback: rollback/139_care_sos_confirm_and_test_down.sql
-- =============================================================================
BEGIN;
ALTER TABLE care_safety_settings
    ADD COLUMN IF NOT EXISTS help_confirm_s INTEGER NOT NULL DEFAULT 10
        CHECK (help_confirm_s BETWEEN 0 AND 30),
    ADD COLUMN IF NOT EXISTS sos_test_every_days INTEGER NOT NULL DEFAULT 30
        CHECK (sos_test_every_days BETWEEN 0 AND 365);

ALTER TABLE care_checkins DROP CONSTRAINT care_checkins_question_kind_check;
ALTER TABLE care_checkins ADD CONSTRAINT care_checkins_question_kind_check
    CHECK (question_kind IN ('meal', 'medication', 'mood', 'pain', 'plans', 'wellbeing', 'custom',
                             'safety', 'morning', 'reminder', 'hydration', 'sos_test'));

ALTER TABLE care_device_events DROP CONSTRAINT care_device_events_kind_check;
ALTER TABLE care_device_events ADD CONSTRAINT care_device_events_kind_check
    CHECK (kind IN ('help', 'fall_started', 'fall_ok', 'checkin_answer', 'checkin_missed', 'impact_off_wrist',
                    'help_cancelled'));
COMMIT;
