-- =============================================================================
-- 134_care_pause_room_and_profile_sizes.sql — IRA CARE: pausing check-ins, the room, volume and
-- text size (safety audit R29, R30, R19; D-161)
--
--   care_people
--     paused_reason   why check-ins are paused, in the carer's words ("in hospital until Friday")
--     paused_until    when check-ins resume by themselves (NULL: until someone resumes them);
--                     the check-in and monitoring passes set status back to 'active' at this time
--     paused_by       the display name of whoever paused them, for "Check-ins paused by {who}"
--     paused_at       when
--     room            an optional room label ("Room 12", "Flat 3, first floor"), said first in an
--                     SOS message when the person is at home (care homes, sheltered housing)
--
--   care_communication_profiles
--     volume          the watch's speaking volume for ordinary lines, 0.5 to 1.0 (default 0.8);
--                     help and fall lines always play at the maximum (SpeechCore.kt)
--     text_scale      the watch's text size, 1.0 to 1.6 times the design size (default 1.0)
--
-- 'paused' (status) pauses check-ins, reminders and talk prompts only. Help from the watch or the
-- phone and a suspected fall still open an SOS and escalate while paused (D-161; care/falls.py,
-- care/routes.py help routes read status IN ('active', 'paused')).
--
-- No new table, so no new RLS. Rollback: rollback/134_care_pause_room_and_profile_sizes_down.sql
-- =============================================================================

BEGIN;

ALTER TABLE care_people
    ADD COLUMN IF NOT EXISTS paused_reason TEXT NOT NULL DEFAULT '' CHECK (length(paused_reason) <= 200),
    ADD COLUMN IF NOT EXISTS paused_until TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS paused_by TEXT NOT NULL DEFAULT '' CHECK (length(paused_by) <= 80),
    ADD COLUMN IF NOT EXISTS paused_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS room TEXT NOT NULL DEFAULT '' CHECK (length(room) <= 80);

ALTER TABLE care_communication_profiles
    ADD COLUMN IF NOT EXISTS volume REAL NOT NULL DEFAULT 0.8 CHECK (volume BETWEEN 0.5 AND 1.0),
    ADD COLUMN IF NOT EXISTS text_scale REAL NOT NULL DEFAULT 1.0 CHECK (text_scale BETWEEN 1.0 AND 1.6);

COMMIT;
