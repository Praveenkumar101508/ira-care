-- =============================================================================
-- 138_care_watch_crash_and_battery_saver.sql — IRA CARE: the watch says when it last crashed and
-- whether the battery saver may stop it (safety audit R1, watch side; D-168)
--
--   care_devices (reported by the watch on every sync; NULL = not reported)
--     last_crash_at                 when the app last ended on an uncaught exception, as the watch
--                                   recorded it before Android restarted the service
--     last_crash_kind               that exception's class, a bare name such as
--                                   'IllegalStateException': never the message or the stack, which
--                                   can carry a name, a position or words the person said. The
--                                   server refuses anything else (care/schemas.py::DeviceReport) and
--                                   the column holds the same rule.
--     battery_optimisation_ignored  TRUE when Android's battery saver leaves IRA running in the
--                                   background (REQUEST_IGNORE_BATTERY_OPTIMIZATIONS granted)
--
-- Additive: columns on an existing table, no new table, so no new RLS. A report without the fields
-- keeps the last values (care/repository.py::record_report).
-- Rollback: rollback/138_care_watch_crash_and_battery_saver_down.sql
-- =============================================================================
BEGIN;
ALTER TABLE care_devices
    ADD COLUMN IF NOT EXISTS last_crash_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS last_crash_kind TEXT
        CHECK (last_crash_kind IS NULL OR last_crash_kind ~ '^[A-Za-z_$][A-Za-z0-9_$]{0,79}$'),
    ADD COLUMN IF NOT EXISTS battery_optimisation_ignored BOOLEAN;
COMMIT;
