-- =============================================================================
-- 140_care_watch_fallback.sql — IRA CARE: how long an urgent event may wait on the watch
-- before its fallback channel is used (safety audit R16; D-170)
--
--   care_safety_settings
--     fallback_after_s  seconds a Help press or the start of a fall may wait in the watch's
--                       outbox, still not delivered to the server, before the watch hands it
--                       to its fallback channel (default 120, 30 to 900). The outbox keeps
--                       retrying regardless. The only channel in any build logs and sends
--                       nothing (watch/.../platform/FallbackChannel.kt): a real second medium
--                       (an SMS to a chosen number, a SIM) is a founder decision.
--
-- Additive column with a default: no new table, so no new RLS.
-- Rollback: rollback/140_care_watch_fallback_down.sql
-- =============================================================================
BEGIN;
ALTER TABLE care_safety_settings
    ADD COLUMN IF NOT EXISTS fallback_after_s INTEGER NOT NULL DEFAULT 120
        CHECK (fallback_after_s BETWEEN 30 AND 900);
COMMIT;
