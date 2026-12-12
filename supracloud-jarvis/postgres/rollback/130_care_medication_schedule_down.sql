-- Rollback of 130_care_medication_schedule.sql. Reminder rows the cycle materialised keep their
-- source ('schedule' is folded back into 'routine' so the older CHECK holds); idempotency keys and
-- the setting are dropped. The one-per-dose guarantee goes with the index: re-apply before the
-- cycle runs again.
BEGIN;
DROP INDEX IF EXISTS idx_care_reminders_idempotency;
DROP INDEX IF EXISTS idx_care_reminders_one_per_dose;
ALTER TABLE care_reminders DROP COLUMN IF EXISTS idempotency_key;
UPDATE care_reminders SET source = 'routine' WHERE source = 'schedule';
ALTER TABLE care_reminders DROP CONSTRAINT IF EXISTS care_reminders_source_check;
ALTER TABLE care_reminders ADD CONSTRAINT care_reminders_source_check
    CHECK (source IN ('conversation', 'carer', 'family', 'routine'));
ALTER TABLE care_safety_settings DROP COLUMN IF EXISTS medication_missed_after_minutes;
COMMIT;
