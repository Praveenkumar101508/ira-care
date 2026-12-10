-- =============================================================================
-- 126_care_device_health_report.sql — IRA CARE: what the wrist knows, on the dashboard (G2, G4, G5)
--
--   care_devices
--     outbox_pending         urgent events (Help, a fall) still waiting on the watch for the
--                            server's answer, as the watch counted them at its last report
--     microphone_permission  whether Talk to IRA can hear the person (NULL = not reported)
--     talk_last_error        the watch's last Talk failure in plain words from a closed list
--                            ('microphone_permission_off', 'no_speech', 'recogniser_busy',
--                            'recogniser_unavailable', 'network', 'other'); '' = none since pairing
--     talk_last_error_at     when that failure happened, as the watch saw it
--
-- Reported by the watch on every sync (POST /devices/me/report). Nothing here raises an alert:
-- the dashboard shows it on the watch card so a carer can see why Talk failed or that a Help
-- request is still waiting on the wrist.
--
-- No new table, so no new RLS. Rollback: rollback/126_care_device_health_report_down.sql
-- =============================================================================

BEGIN;

ALTER TABLE care_devices
    ADD COLUMN IF NOT EXISTS outbox_pending SMALLINT CHECK (outbox_pending IS NULL OR outbox_pending BETWEEN 0 AND 10000),
    ADD COLUMN IF NOT EXISTS microphone_permission BOOLEAN,
    ADD COLUMN IF NOT EXISTS talk_last_error TEXT NOT NULL DEFAULT ''
        CHECK (talk_last_error IN ('', 'microphone_permission_off', 'no_speech', 'recogniser_busy',
                                   'recogniser_unavailable', 'network', 'other')),
    ADD COLUMN IF NOT EXISTS talk_last_error_at TIMESTAMPTZ;

COMMIT;
