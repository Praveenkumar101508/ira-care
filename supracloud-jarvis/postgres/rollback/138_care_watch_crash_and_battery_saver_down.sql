-- Rollback of 138_care_watch_crash_and_battery_saver.sql: the three columns go; nothing else
-- depends on them.
BEGIN;
ALTER TABLE care_devices
    DROP COLUMN IF EXISTS last_crash_at,
    DROP COLUMN IF EXISTS last_crash_kind,
    DROP COLUMN IF EXISTS battery_optimisation_ignored;
COMMIT;
