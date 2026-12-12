-- =============================================================================
-- 130_care_medication_schedule.sql — IRA CARE: one medication schedule, asked once
-- (safety audit R6, hazard H14, decision D-158)
--
--   care_reminders
--     one row per dose     UNIQUE (medication_id, due_at) where medication_id is set. The
--                          check-in cycle materialises a `medication` reminder for every time
--                          on `care_medications.times`, once per local day; a carer's reminder
--                          for the same dose, or a second pass of the cycle, cannot make a second
--                          row, so one dose is asked about once whichever path runs first.
--     source 'schedule'    the rows the cycle materialises from the medication times, told
--                          apart from a carer's ('carer', 'family'), the person's own
--                          ('conversation') and the hydration routine's ('routine').
--     idempotency_key      POST /people/{id}/reminders may carry an Idempotency-Key; the same
--                          key from the same account returns the first row instead of a second.
--                          8 to 120 characters, like the watch's keys (care_device_events).
--
--   care_safety_settings
--     medication_missed_after_minutes   a medication reminder whose time passed this long ago
--                          and that was never asked (quiet hours, the worker down, the watch
--                          offline) with no dose on the record is marked missed and a
--                          care_medication_events row (status 'missed', source 'system') is
--                          written, so the dashboard shows it. Default 120; 30 to 720.
--
-- Additive: two nullable columns, two partial unique indexes, one settings column with a
-- default, one wider CHECK. No existing row changes meaning. The unique index can only fail to
-- build if a medication dose already has two reminder rows; none of the known databases do.
-- Rollback: rollback/130_care_medication_schedule_down.sql
-- =============================================================================

BEGIN;

ALTER TABLE care_reminders DROP CONSTRAINT IF EXISTS care_reminders_source_check;
ALTER TABLE care_reminders ADD CONSTRAINT care_reminders_source_check
    CHECK (source IN ('conversation', 'carer', 'family', 'routine', 'schedule'));

ALTER TABLE care_reminders
    ADD COLUMN IF NOT EXISTS idempotency_key TEXT
        CHECK (idempotency_key IS NULL OR length(idempotency_key) BETWEEN 8 AND 120);

CREATE UNIQUE INDEX IF NOT EXISTS idx_care_reminders_one_per_dose
    ON care_reminders (medication_id, due_at) WHERE medication_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_care_reminders_idempotency
    ON care_reminders (tenant_id, workspace_id, created_by, idempotency_key) WHERE idempotency_key IS NOT NULL;

ALTER TABLE care_safety_settings
    ADD COLUMN IF NOT EXISTS medication_missed_after_minutes INTEGER NOT NULL DEFAULT 120
        CHECK (medication_missed_after_minutes BETWEEN 30 AND 720);

COMMIT;
