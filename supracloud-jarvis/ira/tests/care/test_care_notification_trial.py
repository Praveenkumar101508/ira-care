"""D-150: the notification trial is off by default, bounded, and keeps three facts apart.
Only mock and log-only providers are used here: nothing in this file can send a message."""
from __future__ import annotations

import asyncio
import datetime as dt

import pytest

from care import notification_trial as nt
from care import providers

NOW = dt.datetime(2026, 12, 12, 10, 0, tzinfo=dt.timezone.utc)
A, B, STRANGER = "+447700900001", "+447700900002", "+447700900999"


def _env(**over):
    env = {nt.ENABLE_ENV: "authorised", nt.AUTHORISED_BY_ENV: "Founder One",
           nt.UNTIL_ENV: (NOW + dt.timedelta(hours=2)).isoformat(), nt.RECIPIENTS_ENV: f"{A}, {B}"}
    env.update(over)
    return {k: v for k, v in env.items() if v is not None}


def _cfg(**over):
    return nt.config_from_env(_env(**over), now=NOW)


def _refused(**over) -> str:
    with pytest.raises(nt.TrialRefused) as e:
        nt.config_from_env(_env(**over), now=NOW)
    return e.value.code


class MockProvider:
    """Records what it was asked and answers with a scripted outcome per call."""
    name = "mock"

    def __init__(self, *outcomes):
        self.outcomes, self.sent = list(outcomes), []

    async def send_sms(self, to, text):
        self.sent.append((to, text))
        return self.outcomes.pop(0) if self.outcomes else providers.Delivery("accepted", "ok", "SMREF")

    async def call(self, to, text):                       # a trial never calls
        raise AssertionError("a notification trial must never place a call")


def run(coro):
    return asyncio.run(coro)


# ── off by default, and each part of the authorisation is required ──────────────

def test_the_trial_is_off_unless_explicitly_authorised():
    assert _refused(**{nt.ENABLE_ENV: None}) == "disabled"
    for word in ("", "true", "1", "yes", "on", "enabled", "AUTHORISED?"):
        assert _refused(**{nt.ENABLE_ENV: word}) == "disabled", word
    with pytest.raises(nt.TrialRefused):
        nt.config_from_env({}, now=NOW)


def test_it_needs_a_named_authoriser_an_expiry_and_approved_numbers():
    assert _refused(**{nt.AUTHORISED_BY_ENV: ""}) == "no_authoriser"
    assert _refused(**{nt.UNTIL_ENV: None}) == "no_expiry"
    assert _refused(**{nt.UNTIL_ENV: "tomorrow"}) == "no_expiry"
    assert _refused(**{nt.UNTIL_ENV: "2026-12-12T11:00:00"}) == "no_expiry", "no time zone"
    assert _refused(**{nt.UNTIL_ENV: (NOW - dt.timedelta(minutes=1)).isoformat()}) == "expired"
    assert _refused(**{nt.UNTIL_ENV: (NOW + dt.timedelta(hours=25)).isoformat()}) == "expiry_too_far"
    assert _refused(**{nt.RECIPIENTS_ENV: ""}) == "no_recipients"
    assert _refused(**{nt.RECIPIENTS_ENV: "07700900001"}) == "bad_recipient", "international format only"
    assert _refused(**{nt.RECIPIENTS_ENV: f"{A},999"}) == "bad_recipient"
    assert _refused(**{nt.RECIPIENTS_ENV: f"{A},+999"}) in ("bad_recipient", "emergency_number")


def test_the_bounds_have_hard_caps_that_a_setting_cannot_raise():
    cfg = _cfg()
    assert (cfg.max_messages, cfg.max_retries) == (3, 1)
    cfg = _cfg(**{nt.MAX_MESSAGES_ENV: "50", nt.MAX_RETRIES_ENV: "9"})
    assert (cfg.max_messages, cfg.max_retries) == (nt.HARD_MAX_MESSAGES, nt.HARD_MAX_RETRIES)
    cfg = _cfg(**{nt.MAX_MESSAGES_ENV: "nonsense", nt.MAX_RETRIES_ENV: "-4"})
    assert cfg.max_messages == 3 and cfg.max_retries == 1


# ── what is sent, to whom ─────────────────────────────────────────────────────

def test_only_approved_numbers_are_messaged_and_a_stranger_is_refused_without_sending():
    provider = MockProvider()
    ledger = run(nt.run_trial(provider, [A, STRANGER, B], _cfg(), now=NOW))
    assert [to for to, _ in provider.sent] == [A, B]
    assert [a.refusal_code for a in ledger.attempts] == [None, "not_approved", None]
    assert ledger.attempts[1].acceptance == "refused"


def test_an_emergency_number_is_never_contacted_even_if_it_slipped_past_the_list():
    provider = MockProvider()
    cfg = nt.TrialConfig("F", NOW + dt.timedelta(hours=1), frozenset({"+999", A}), 3, 1)
    ledger = run(nt.run_trial(provider, ["+999", A], cfg, now=NOW))
    assert [to for to, _ in provider.sent] == [A]
    assert ledger.attempts[0].refusal_code == "emergency_number"
    # And the provider's own guard refuses the real service numbers too.
    for number in ("999", "112", "+112", "911", "0112"):
        with pytest.raises(providers.EmergencyNumberRefused):
            run(providers.LogOnlyProvider().send_sms(number, "x"))


def test_the_message_count_is_bounded_and_the_text_is_a_fixed_fictional_template():
    provider = MockProvider()
    cfg = _cfg(**{nt.MAX_MESSAGES_ENV: "1"})
    ledger = run(nt.run_trial(provider, [A, B, A], cfg, now=NOW))
    assert len(provider.sent) == 1
    assert [a.refusal_code for a in ledger.attempts] == [None, "message_limit", "message_limit"]
    text = provider.sent[0][1]
    assert text.startswith("TEST ONLY") and "Nobody needs help" in text and len(text) < 160


def test_retries_are_bounded_and_a_provider_that_never_works_is_reported_as_failed():
    provider = MockProvider(*[providers.Delivery("failed", "provider answered 500")] * 10)
    ledger = run(nt.run_trial(provider, [A], _cfg(), now=NOW))
    assert len(provider.sent) == 2, "one message plus one retry"
    a = ledger.attempts[0]
    assert a.acceptance == "failed" and a.attempt == 2 and "500" in a.acceptance_detail
    assert ledger.end_to_end() == "failed_at_provider_acceptance"


def test_a_retry_that_succeeds_counts_once():
    provider = MockProvider(providers.Delivery("failed", "timeout"), providers.Delivery("accepted", "ok", "SMX"))
    ledger = run(nt.run_trial(provider, [A], _cfg(), now=NOW))
    assert len(provider.sent) == 2 and ledger.attempts[0].acceptance == "accepted"
    assert len(ledger.attempts) == 1


def test_a_trial_that_outlives_its_authorisation_stops_sending():
    provider = MockProvider()
    later = NOW + dt.timedelta(hours=3)                         # authorisation ended after 2 hours
    ledger = run(nt.run_trial(provider, [A], _cfg(), now=later))
    assert provider.sent == [] and ledger.attempts[0].refusal_code == "expired"


# ── three separate facts, and no secrets ──────────────────────────────────────

def test_the_log_only_provider_is_never_reported_as_a_real_send():
    ledger = run(nt.run_trial(providers.LogOnlyProvider(), [A], _cfg(), now=NOW))
    assert ledger.attempts[0].acceptance == "logged_only"
    assert ledger.end_to_end().startswith("not_real")


def test_acceptance_delivery_and_acknowledgement_never_stand_in_for_each_other():
    ledger = run(nt.run_trial(MockProvider(), [A], _cfg(), now=NOW))
    assert ledger.end_to_end() == "incomplete: accepted but delivery not confirmed"
    ledger.record_delivery(0, "delivered", "handset reported delivery")
    assert ledger.end_to_end() == "incomplete: delivered but no human acknowledgement recorded"
    ledger.record_acknowledgement(0, True, NOW)
    assert ledger.end_to_end() == "passed"
    rep = ledger.report()
    assert rep["provider_acceptance"]["accepted"] == 1 and rep["delivery_status"]["delivered"] == 1
    assert rep["human_acknowledgement"]["acknowledged"] == 1


def test_an_acknowledgement_without_a_delivery_report_is_not_a_pass():
    ledger = run(nt.run_trial(MockProvider(), [A], _cfg(), now=NOW))
    ledger.record_acknowledgement(0, True, NOW)         # the person saw it, but no delivery report was read
    assert ledger.end_to_end() == "incomplete: accepted but delivery not confirmed"


def test_a_delivery_status_cannot_be_recorded_for_a_message_the_provider_never_accepted():
    ledger = run(nt.run_trial(MockProvider(providers.Delivery("failed", "x"), providers.Delivery("failed", "x")), [A], _cfg(), now=NOW))
    with pytest.raises(ValueError):
        ledger.record_delivery(0, "delivered")
    with pytest.raises(ValueError):
        run(nt.run_trial(MockProvider(), [A], _cfg(), now=NOW)).record_delivery(0, "bogus")


def test_the_report_carries_masked_numbers_and_never_a_reference_or_credential():
    ledger = run(nt.run_trial(MockProvider(providers.Delivery("accepted", "ok", "SMsecretref123")), [A], _cfg(), now=NOW))
    blob = repr(ledger.report())
    assert A not in blob and "SMsecretref123" not in blob and "Founder One" in blob
    assert ledger.report()["attempts"][0]["to_masked"].endswith(A[-4:])
    assert ledger.report()["attempts"][0]["provider_ref_present"] is True


def test_the_watch_test_server_workflow_still_refuses_messaging_settings():
    import pathlib
    wf = (pathlib.Path(__file__).resolve().parents[4] / ".github/workflows/watch-device-test.yml").read_text()
    assert "IRA_CARE_TWILIO_" in wf and "refusing" in wf, "the device test server must keep refusing a provider"
    assert "IRA_CARE_NOTIFICATION_TRIAL" not in wf


def test_the_trial_workflow_is_off_by_default_manual_only_and_never_calls():
    import pathlib
    import yaml
    path = pathlib.Path(__file__).resolve().parents[4] / ".github/workflows/notification-trial.yml"
    doc = yaml.safe_load(path.read_text())
    on = doc.get("on", doc.get(True))
    assert set(on) == {"workflow_dispatch"}
    job = doc["jobs"]["trial"]
    assert job["if"].replace(" ", "") == "${{vars.IRA_NOTIFICATION_TRIAL_ENABLED=='true'}}", "a repository variable gates it"
    assert job["environment"] == "notification-trial"
    text = path.read_text()
    assert "I AUTHORISE A REAL TEXT TO MY OWN TEST PHONES" in text
    assert "secrets.IRA_TRIAL_RECIPIENTS" in text, "recipients are a secret: the repository is public"
    assert "send_call" not in text and ".call(" not in text
    assert doc["jobs"]["trial"]["timeout-minutes"] <= 15
