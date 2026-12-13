-- =============================================================================
-- 135_care_model_usage.sql — IRA CARE: metering of model calls, and who closed an alert (D-163; R46, R41)
--
--   care_model_usage
--     One row per call to the conversation model, the emergency judge or the answer
--     classifier: which care team, which person (when the call was for one), what the
--     call was for, which model answered, how many characters went in and came out, how
--     long it took and whether it succeeded. NEVER the words: no prompt, no reply, no
--     summary is stored here, only sizes and times (the transcript tables hold words under
--     their own consent rules). Written by care/usage.py from the model wrapper on every
--     call, success or failure, so the running cost of a care team can be added up
--     (GET /operator/health model_use) and a person's monthly count shown on their status.
--     Insert-only for the runtime (SELECT, INSERT, DELETE; no UPDATE); removed by the
--     retention purge (recorded_at), with the person (ON DELETE CASCADE) and with the tenant.
--
--   care_alerts
--     resolved_by_user_id   the account that closed the alert from the dashboard or the app
--                           (NULL when the server closed it: an "I'm OK", a visit, a fall check)
--     resolved_by           the name shown for who closed it, as the incident report prints it
--                           ('' until migrated rows are closed again; the report then says "IRA CARE")
--
-- Nothing here raises an alert or changes a safety rule.
-- The reserved values are shared with the other safety-audit migrations (127 to 136) so their
-- order of application does not matter.
--
-- Rollback: rollback/135_care_model_usage_down.sql
-- =============================================================================

BEGIN;

CREATE TABLE care_model_usage (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL
                        DEFAULT NULLIF(current_setting('app.tenant_id', true), '')::uuid
                        REFERENCES tenants(id) ON DELETE CASCADE,
    workspace_id    UUID NOT NULL
                        DEFAULT NULLIF(current_setting('app.workspace_id', true), '')::uuid,
    person_id       UUID REFERENCES care_people(id) ON DELETE CASCADE,
    recorded_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    purpose         TEXT NOT NULL CHECK (purpose IN ('checkin', 'answer', 'talk', 'judge', 'classifier')),
    model           TEXT NOT NULL DEFAULT '' CHECK (length(model) <= 80),
    prompt_chars    INTEGER NOT NULL DEFAULT 0 CHECK (prompt_chars BETWEEN 0 AND 10000000),
    reply_chars     INTEGER NOT NULL DEFAULT 0 CHECK (reply_chars BETWEEN 0 AND 10000000),
    duration_ms     INTEGER NOT NULL DEFAULT 0 CHECK (duration_ms BETWEEN 0 AND 86400000),
    ok              BOOLEAN NOT NULL,
    CONSTRAINT care_model_usage_workspace_in_tenant_fkey
        FOREIGN KEY (tenant_id, workspace_id) REFERENCES workspaces(tenant_id, id) ON DELETE CASCADE
);
CREATE INDEX idx_care_model_usage_month ON care_model_usage (tenant_id, workspace_id, recorded_at DESC);
CREATE INDEX idx_care_model_usage_person ON care_model_usage (person_id, recorded_at DESC);

ALTER TABLE care_model_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE care_model_usage FORCE ROW LEVEL SECURITY;
CREATE POLICY care_model_usage_select ON care_model_usage FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_model_usage_insert ON care_model_usage FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_model_usage_delete ON care_model_usage FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
REVOKE ALL ON care_model_usage FROM PUBLIC;
REVOKE ALL ON care_model_usage FROM ira_app, ira_worker;
-- No UPDATE: a call, once counted, is what happened. DELETE for retention and erasure.
GRANT SELECT, INSERT, DELETE ON care_model_usage TO ira_app, ira_worker;

ALTER TABLE care_alerts
    ADD COLUMN IF NOT EXISTS resolved_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS resolved_by TEXT NOT NULL DEFAULT '' CHECK (length(resolved_by) <= 120);

COMMIT;
