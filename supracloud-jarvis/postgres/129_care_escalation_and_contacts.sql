-- =============================================================================
-- 129_care_escalation_and_contacts.sql — IRA CARE: per-tier waits, contacts that are
-- verified, tested and flagged (safety audit R24, R26; D-156)
--
--   care_safety_settings
--     ack_wait_tier2_minutes   how long tier 2 is given before tier 3 is reached; NULL (the
--                              default) means "the same as ack_wait_minutes", so nothing
--                              changes until a manager sets it. 1 to 60.
--     ack_wait_tier3_minutes   how long between tier-3 repeats (or after the monitoring
--                              centre is told); NULL = ack_wait_minutes. 1 to 60.
--     test_alert_every_days    how often each circle member is sent a clearly worded TEST
--                              message to confirm they can still be reached (90). 0 = off.
--
--   care_circle_members
--     verified_at              when the member last proved a message from IRA CARE reached
--                              them: typed back a verification code, or confirmed a test
--     verification_code_hash   the SHA-256 of the code last sent, never the code itself
--     verification_sent_at     when it was sent; the code is good for a short while only
--     last_test_alert_at       when a test message was last queued to this member
--     consecutive_failures     messages in a row that could not be delivered (any channel,
--                              alert or test). Reset to 0 by a delivery or a confirmation.
--     flagged_reason           set when consecutive_failures reaches the limit: shown on the
--                              circle, and the chain treats this member's channels as failed
--                              when deciding whether a whole tier has failed. The member is
--                              STILL messaged: a flag never silently skips a human.
--
--   care_contact_messages
--     A verification or a test message to one circle member. NOT an alert and never opens
--     one: it has no alert row, no tier, no acknowledgement, and pages nobody else. Its own
--     small outbox (tries, next_try_at, finished_at) is sent by the same dispatcher as the
--     alert messages (care/delivery.py), with the same providers, time limits and retries.
--     `body` holds the words to send (a verification body carries the code) and is cleared
--     the moment the provider has been asked, so no code outlives its sending. `outcome` is
--     what the provider said and no more; `confirmed_at` is the member saying they got it.
--
--   care_alerts.kind
--     The reserved kinds are shared with the other safety-audit migrations (127 to 136) so
--     their order of application does not matter. This branch uses none of them for an
--     alert: a contact test is a care_contact_messages row, not a care_alerts row.
--
-- Rollback: rollback/129_care_escalation_and_contacts_down.sql
-- =============================================================================

BEGIN;

ALTER TABLE care_safety_settings
    ADD COLUMN IF NOT EXISTS ack_wait_tier2_minutes INTEGER
        CHECK (ack_wait_tier2_minutes IS NULL OR ack_wait_tier2_minutes BETWEEN 1 AND 60),
    ADD COLUMN IF NOT EXISTS ack_wait_tier3_minutes INTEGER
        CHECK (ack_wait_tier3_minutes IS NULL OR ack_wait_tier3_minutes BETWEEN 1 AND 60),
    ADD COLUMN IF NOT EXISTS test_alert_every_days INTEGER NOT NULL DEFAULT 90
        CHECK (test_alert_every_days BETWEEN 0 AND 365);

ALTER TABLE care_circle_members
    ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS verification_code_hash TEXT CHECK (verification_code_hash IS NULL OR length(verification_code_hash) = 64),
    ADD COLUMN IF NOT EXISTS verification_sent_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS last_test_alert_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS consecutive_failures INTEGER NOT NULL DEFAULT 0 CHECK (consecutive_failures BETWEEN 0 AND 100000),
    ADD COLUMN IF NOT EXISTS flagged_reason TEXT CHECK (flagged_reason IS NULL OR length(flagged_reason) BETWEEN 1 AND 400);

CREATE TABLE care_contact_messages (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL
                        DEFAULT NULLIF(current_setting('app.tenant_id', true), '')::uuid
                        REFERENCES tenants(id) ON DELETE CASCADE,
    workspace_id    UUID NOT NULL
                        DEFAULT NULLIF(current_setting('app.workspace_id', true), '')::uuid,
    person_id       UUID NOT NULL REFERENCES care_people(id) ON DELETE CASCADE,
    member_id       UUID NOT NULL REFERENCES care_circle_members(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN ('verification', 'contact_test')),
    channel         TEXT NOT NULL CHECK (channel IN ('push', 'sms', 'email')),
    -- The words to send; emptied once the provider has been asked (a code never outlives its sending).
    body            TEXT NOT NULL DEFAULT '' CHECK (length(body) <= 1000),
    outcome         TEXT NOT NULL DEFAULT 'queued'
                        CHECK (outcome IN ('queued', 'logged', 'accepted', 'delivered', 'failed', 'skipped')),
    detail          TEXT NOT NULL DEFAULT '' CHECK (length(detail) <= 1000),
    provider_ref    TEXT NOT NULL DEFAULT '' CHECK (length(provider_ref) <= 200),
    tries           SMALLINT NOT NULL DEFAULT 0 CHECK (tries BETWEEN 0 AND 20),
    next_try_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at     TIMESTAMPTZ,
    confirmed_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT care_contact_messages_workspace_in_tenant_fkey
        FOREIGN KEY (tenant_id, workspace_id) REFERENCES workspaces(tenant_id, id) ON DELETE CASCADE
);
CREATE INDEX idx_care_contact_messages_member ON care_contact_messages (tenant_id, workspace_id, member_id, created_at DESC);
CREATE INDEX idx_care_contact_messages_due ON care_contact_messages (tenant_id, workspace_id, next_try_at)
    WHERE finished_at IS NULL;

ALTER TABLE care_contact_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE care_contact_messages FORCE ROW LEVEL SECURITY;
CREATE POLICY care_contact_messages_select ON care_contact_messages FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_contact_messages_insert ON care_contact_messages FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_contact_messages_update ON care_contact_messages FOR UPDATE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_contact_messages_delete ON care_contact_messages FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
REVOKE ALL ON care_contact_messages FROM PUBLIC;
REVOKE ALL ON care_contact_messages FROM ira_app, ira_worker;
-- UPDATE for the outbox and the provider's answer; DELETE for retention and erasure.
GRANT SELECT, INSERT, UPDATE, DELETE ON care_contact_messages TO ira_app, ira_worker;

-- The reserved kinds are shared with the other safety-audit migrations (127 to 136) so their order of application does not matter.
ALTER TABLE care_alerts DROP CONSTRAINT care_alerts_kind_check;
ALTER TABLE care_alerts ADD CONSTRAINT care_alerts_kind_check
    CHECK (kind IN ('help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired',
        'watch_offline', 'low_battery_warning', 'connectivity_failure', 'fleet_offline',
        'fall_answered_ok', 'inactivity', 'watch_knock', 'sos_test_failed', 'consent_withdrawn',
        'contact_test', 'model_unreachable', 'help_cancelled'));

COMMIT;
