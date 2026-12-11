-- =============================================================================
-- 127_care_offline_alerts.sql — IRA CARE: the server notices when IRA is offline
-- (safety audit R1, R8, R17, R18; decision D-154)
--
--   care_safety_settings (per person; every column has a safe default)
--     offline_alert_minutes       nothing heard from the watch for this long -> 'watch_offline'
--                                 (default 10, 1..1440). `no_sync` (30, a notice) is unchanged
--                                 and is not raised while the same silence already raised this.
--     offline_alert_severity      'urgent' (default: tiers 1, 2, 3 until acknowledged, so staff
--                                 hear as well as family) or 'notice' (tier 1, once)
--     auto_resolve_offline        FALSE (default): when the watch reports again the alert gets a
--                                 "watch back online" note and a person closes it. TRUE: resolved
--                                 automatically with the outcome written on the record.
--     battery_warn_percent        a 'low_battery_warning' notice to tier 1 under this (default 30, 1..99)
--     battery_alert_severity      'low_battery' (under battery_alert_percent, default 15) is now
--                                 'urgent' by default so staff hear it; 'notice' restores the old
--                                 behaviour for one person
--     connectivity_alert_minutes  a 'connectivity_failure' notice when the watch has reported no
--                                 network or no SIM for this long (default 30, 1..1440)
--
--   care_devices (reported by the watch on every sync; NULL / 'unknown' = not reported)
--     charging              the watch is on its charger: battery alerts are not raised while it is
--     network               'cellular' | 'wifi' | 'none' | 'unknown'
--     sim_state             a short lower-case word from the watch, e.g. 'ready', 'absent', 'unknown'
--     connectivity_lost_at  when the watch first reported network 'none' or sim_state 'absent';
--                           cleared by a report that says otherwise
--
--   care_alerts.kind  + 'watch_offline'        IRA is offline on the person's watch (R1)
--                     + 'low_battery_warning'  first battery level (R8)
--                     + 'connectivity_failure' no network or no SIM for too long (R17)
--                     + 'fleet_offline'        several watches in one workspace silent at once (R18);
--                                              care_alerts needs a person, so it is on the record
--                                              of the person whose watch went silent last, with
--                                              details.fleet = true and the others named in details
--
-- Additive: columns with defaults and one constraint widened. No new table, so no new RLS.
-- The kind list carries every kind the safety-audit branches (127 to 136) add, used here or not,
-- so that applying those migrations in any order leaves every branch's kinds allowed.
-- Rollback: rollback/127_care_offline_alerts_down.sql
-- =============================================================================

BEGIN;

ALTER TABLE care_safety_settings
    ADD COLUMN IF NOT EXISTS offline_alert_minutes INTEGER NOT NULL DEFAULT 10
        CHECK (offline_alert_minutes BETWEEN 1 AND 1440),
    ADD COLUMN IF NOT EXISTS offline_alert_severity TEXT NOT NULL DEFAULT 'urgent'
        CHECK (offline_alert_severity IN ('notice', 'urgent')),
    ADD COLUMN IF NOT EXISTS auto_resolve_offline BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS battery_warn_percent INTEGER NOT NULL DEFAULT 30
        CHECK (battery_warn_percent BETWEEN 1 AND 99),
    ADD COLUMN IF NOT EXISTS battery_alert_severity TEXT NOT NULL DEFAULT 'urgent'
        CHECK (battery_alert_severity IN ('notice', 'urgent')),
    ADD COLUMN IF NOT EXISTS connectivity_alert_minutes INTEGER NOT NULL DEFAULT 30
        CHECK (connectivity_alert_minutes BETWEEN 1 AND 1440);

ALTER TABLE care_devices
    ADD COLUMN IF NOT EXISTS charging BOOLEAN,
    ADD COLUMN IF NOT EXISTS network TEXT NOT NULL DEFAULT 'unknown'
        CHECK (network IN ('cellular', 'wifi', 'none', 'unknown')),
    ADD COLUMN IF NOT EXISTS sim_state TEXT NOT NULL DEFAULT 'unknown'
        CHECK (sim_state ~ '^[a-z_]{1,24}$'),
    ADD COLUMN IF NOT EXISTS connectivity_lost_at TIMESTAMPTZ;

ALTER TABLE care_alerts DROP CONSTRAINT care_alerts_kind_check;
ALTER TABLE care_alerts ADD CONSTRAINT care_alerts_kind_check
    CHECK (kind IN ('help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired',
        -- The reserved kinds are shared with the other safety-audit migrations (127 to 136) so their order of application does not matter.
        'watch_offline', 'low_battery_warning', 'connectivity_failure', 'fleet_offline',
        'fall_answered_ok', 'inactivity', 'watch_knock', 'sos_test_failed', 'consent_withdrawn',
        'contact_test', 'model_unreachable', 'help_cancelled'));

COMMIT;
