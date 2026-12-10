-- Rollback of 126_care_device_health_report.sql. The columns hold only the watch's last report,
-- which the next sync after a re-apply would send again: nothing of lasting value is lost.
BEGIN;
ALTER TABLE care_devices
    DROP COLUMN IF EXISTS outbox_pending,
    DROP COLUMN IF EXISTS microphone_permission,
    DROP COLUMN IF EXISTS talk_last_error,
    DROP COLUMN IF EXISTS talk_last_error_at;
COMMIT;
