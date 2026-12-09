-- =============================================================================
-- 125_care_health_readings.sql — IRA CARE: wellness readings the person chose to share (D-142)
--
--   care_health_readings
--     Steps, heart rate, resting heart rate, sleep, blood oxygen and active minutes,
--     each marked with where it came from: the IRA watch, or the person's own phone
--     reading Health Connect (with the app that wrote it, e.g. Samsung Health), or,
--     later, Apple Health. Stored only for the kinds the person shares, checked again
--     here on arrival (care_consents 'health_share_<kind>').
--     Wellness readings only. Kept apart from care_vitals on purpose: no safety rule,
--     escalation, alert or clinical advice reads this table (D-142). Blood oxygen in
--     particular drives nothing until it is clinically validated.
--     Insert-only for the runtime (a re-sent reading is ignored); removed by the
--     retention purge (by recorded_at), with the person (ON DELETE CASCADE), and with
--     the tenant.
--
--   care_consents.kind  + 'health_share_steps', 'health_share_heart_rate',
--                         'health_share_resting_heart_rate', 'health_share_sleep_minutes',
--                         'health_share_spo2', 'health_share_active_minutes'
--
-- Rollback: rollback/125_care_health_readings_down.sql
-- =============================================================================

BEGIN;

CREATE TABLE care_health_readings (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL
                        DEFAULT NULLIF(current_setting('app.tenant_id', true), '')::uuid
                        REFERENCES tenants(id) ON DELETE CASCADE,
    workspace_id    UUID NOT NULL
                        DEFAULT NULLIF(current_setting('app.workspace_id', true), '')::uuid,
    person_id       UUID NOT NULL REFERENCES care_people(id) ON DELETE CASCADE,
    device_id       UUID REFERENCES care_devices(id) ON DELETE SET NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('steps', 'heart_rate', 'resting_heart_rate',
                                                  'sleep_minutes', 'spo2', 'active_minutes')),
    value           DOUBLE PRECISION NOT NULL,
    unit            TEXT NOT NULL DEFAULT '' CHECK (length(unit) <= 16),
    -- 'sample': one measurement at recorded_at. 'day': a day's total starting at recorded_at.
    period          TEXT NOT NULL DEFAULT 'sample' CHECK (period IN ('sample', 'day')),
    recorded_at     TIMESTAMPTZ NOT NULL,
    origin          TEXT NOT NULL CHECK (origin IN ('ira_watch', 'health_connect', 'apple_health')),
    -- The app that wrote the reading into Health Connect, as the phone reports it.
    origin_app      TEXT NOT NULL DEFAULT '' CHECK (length(origin_app) <= 60),
    received_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT care_health_readings_workspace_in_tenant_fkey
        FOREIGN KEY (tenant_id, workspace_id) REFERENCES workspaces(tenant_id, id) ON DELETE CASCADE
);
CREATE INDEX idx_care_health_readings_series
    ON care_health_readings (tenant_id, workspace_id, person_id, kind, recorded_at DESC);
CREATE UNIQUE INDEX idx_care_health_readings_dedupe
    ON care_health_readings (person_id, kind, origin, period, recorded_at);

ALTER TABLE care_health_readings ENABLE ROW LEVEL SECURITY;
ALTER TABLE care_health_readings FORCE ROW LEVEL SECURITY;
CREATE POLICY care_health_readings_select ON care_health_readings FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_health_readings_insert ON care_health_readings FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_health_readings_delete ON care_health_readings FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
REVOKE ALL ON care_health_readings FROM PUBLIC;
REVOKE ALL ON care_health_readings FROM ira_app, ira_worker;
-- No UPDATE: a reading, once stored, is what the source said. DELETE for retention and erasure.
GRANT SELECT, INSERT, DELETE ON care_health_readings TO ira_app, ira_worker;

ALTER TABLE care_consents DROP CONSTRAINT care_consents_kind_check;
ALTER TABLE care_consents ADD CONSTRAINT care_consents_kind_check
    CHECK (kind IN ('transcripts_family', 'transcripts_carer', 'transcripts_organisation',
                    'health_data_family', 'data_retention', 'topics', 'activity_sharing',
                    'health_share_steps', 'health_share_heart_rate', 'health_share_resting_heart_rate',
                    'health_share_sleep_minutes', 'health_share_spo2', 'health_share_active_minutes'));

COMMIT;
