"""Connectors — Gmail, Calendar and Drive, behind one governed gateway.

Phase 7. The order below is the order a call travels, and the seam in
`core/interfaces/connector_gateway.py` specifies it:

    ConnectorCall
        ↓
    gateway.py      account + scope + rung, then the Phase 4 broker
        ↓
    taint.py        content read from outside cannot authorise an action
        ↓
    google.py       the connector holds the credential; the caller never does
        ↓
    secrets.py      the ONLY module that decrypts a token
        ↓
    store.py        tenant-scoped, RLS, receipts append-only
        ↓
    ActionReceipt   produced by the gateway, not by the agent that asked

── The three claims, and their limits ──────────────────────────────────────

**"Injected text in an email cannot make IRA act."** True, and it does not
depend on detecting the injection. Every side-effecting connector action has
`max_effect = REQUIRE_CONFIRMATION` (Phase 4), and `ticket.issue` refuses to
mint for a non-permissive effect — so no ticket can exist for `email.send`.
`tests/connectors/test_injection_cannot_act.py` locks that, separately from the
taint clamp, so a regression in one cannot hide behind the other.

**"The model never reaches a credential."** Enforced by an AST test over every
module (`tests/architecture/test_credential_boundary.py`), not by convention.
There is no function anywhere that returns a token.

**"IRA reads your mail; it does not send."** A property of the CREDENTIAL:
`oauth.OPERATION_SCOPES` never requests a send scope and `REFUSED_SCOPES`
refuses `gmail.send` with a reason. Drafts go to the Drafts folder, which
`gmail.compose` permits and which cannot send.

What is NOT claimed: no live Google endpoint was reachable from this
environment, so the token exchange and the API round trips are unverified
against the real service. Request shapes and response parsing are tested against
a fake transport. The encryption key comes from the process environment, not a
KMS — the database alone is not enough to read a token, but the database plus
the environment is. Both limits are stated in CONNECTOR_MODEL.md.
"""
from __future__ import annotations

import importlib

#: Each exported name and the submodule it lives in. Loaded on first use (PEP 562), so importing one
#: submodule (the care service imports only `care_access_notes`, which needs only `secrets`) no longer
#: loads the Gmail, Calendar and Drive connectors, the OAuth flow and the gateway (round 13).
_EXPORTS: dict[str, str] = {
    "CONNECTORS": "core.connectors.oauth",
    "ConnectedAccount": "core.connectors.gateway",
    "ConnectorRefused": "core.connectors.gateway",
    "CredentialTampered": "core.connectors.secrets",
    "EMPTY_INFLUENCES": "core.connectors.taint",
    "GmailConnector": "core.connectors.google",
    "GoogleCalendarConnector": "core.connectors.google",
    "GoogleDriveConnector": "core.connectors.google",
    "HttpxTransport": "core.connectors.google",
    "IRAConnectorGateway": "core.connectors.gateway",
    "Influences": "core.connectors.taint",
    "InvalidState": "core.connectors.oauth",
    "MissingEncryptionKey": "core.connectors.secrets",
    "OAuthError": "core.connectors.oauth",
    "OAuthNotConfigured": "core.connectors.oauth",
    "OPERATION_ACCESS": "core.connectors.gateway",
    "OPERATION_POLICY": "core.connectors.gateway",
    "OPERATION_SCOPES": "core.connectors.oauth",
    "PendingAuthorisation": "core.connectors.oauth",
    "Provenance": "core.connectors.taint",
    "REFUSED_SCOPES": "core.connectors.oauth",
    "ScopeRefused": "core.connectors.oauth",
    "SealedSecret": "core.connectors.secrets",
    "StoredState": "core.connectors.oauth",
    "TaintedText": "core.connectors.taint",
    "Transport": "core.connectors.google",
    "all_connectors": "core.connectors.google",
    "begin": "core.connectors.oauth",
    "build_gateway": "core.connectors.gateway",
    "clamp_for_taint": "core.connectors.taint",
    "influences_of": "core.connectors.taint",
    "is_available": "core.connectors.oauth",
    "scopes_for": "core.connectors.oauth",
    "seal": "core.connectors.secrets",
    "tainted": "core.connectors.taint",
    "use_secret": "core.connectors.secrets",
    "use_secret_async": "core.connectors.secrets",
    "verify_callback": "core.connectors.oauth",
}

__all__ = [
    "CONNECTORS",
    "EMPTY_INFLUENCES",
    "OPERATION_ACCESS",
    "OPERATION_POLICY",
    "OPERATION_SCOPES",
    "REFUSED_SCOPES",
    "ConnectedAccount",
    "ConnectorRefused",
    "CredentialTampered",
    "GmailConnector",
    "GoogleCalendarConnector",
    "GoogleDriveConnector",
    "HttpxTransport",
    "IRAConnectorGateway",
    "Influences",
    "InvalidState",
    "MissingEncryptionKey",
    "OAuthError",
    "OAuthNotConfigured",
    "PendingAuthorisation",
    "Provenance",
    "ScopeRefused",
    "SealedSecret",
    "StoredState",
    "TaintedText",
    "Transport",
    "all_connectors",
    "begin",
    "build_gateway",
    "clamp_for_taint",
    "influences_of",
    "is_available",
    "scopes_for",
    "seal",
    "tainted",
    "use_secret",
    "use_secret_async",
    "verify_callback",
]


def __getattr__(name: str):
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(module), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))
