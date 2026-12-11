# The three endurance tests (D-151)

Written 11 December 2026. This corrects a contradiction in the device checklist: row **D20** of
`docs/device/GALAXY_WATCH4_TEST_GUIDE.md` asked for **24 hours with the watch connected to a test server**, but the
watch test-server workflow (`.github/workflows/watch-device-test.yml`) stays up for **5 hours at most**, because a
free standard GitHub runner stops a job at 6 hours. No run of that workflow can satisfy D20 as written, and it must
not be "satisfied" by adding a short connected result to an offline battery result.

D20 is therefore **three tests**. They are judged separately, by `scripts/device/endurance_check.py`, and a pass in one
says nothing about another. `D20` in the checklist now points here.

| | Test | Server needed | Longest possible here | What a pass means | What it does **not** mean |
|---|---|---|---|---|---|
| **A** | Local device endurance | none | 24 h or more, on the owner's wrist | the watch alone survived a day unplugged | anything about connected operation |
| **B** | Connected engineering session | the 5-hour test server | up to 5 h | every connected function works in one session | anything about 24-hour operation |
| **C** | Continuous 24-hour connected endurance | a **persistent** server | needs a server that stays up for a day | watch and server observed together for 24 h | (this is the strongest claim; it is **blocked** today) |

## A. Local device endurance

Measures: battery consumption, background-service survival, application restarts, sensor sampling, local queue
behaviour, offline storage, device stability.

**Procedure.** Start from a full charge. `DiagnosticsReceiver … --es cmd start` (the row D1 command). Wear the watch for
24 hours unplugged, including a night. The test server does **not** need to run: the app keeps working and queues what
it cannot send. During the day, press **Help** once while offline and answer one synthetic fall (rows D7 and D10), so the
offline queue is exercised. At the end run `--es cmd report`, then copy the start report (from D1 / test 7) and the end report.

**Judge.** `python3 scripts/device/endurance_check.py A --start start.json --end end.json`.

**Pass** only when all hold: the end report spans at least **23.5 h** from `diagnostics_started_at` to `written_at`;
`battery.percent_now` is at least **15** (the product's default low-battery alert line); `background_kills_since_start`
is **0**; there is no `CRASH`, `CRASH_NATIVE`, `ANR` or `INITIALIZATION_FAILURE` exit; the 15-minute battery samples show
**no gap** over 45 minutes (`wear_events.dataGaps` 0); the watch was not charging at the end. A missing field is
`incomplete`, never assumed good. A watch that is charged during the day is an invalid run, not a pass.

**Known limitations.** One watch, one wearer, one day. Heart-rate sampling rate and gaps come from the report's sensor
section (accelerometer 50 Hz check). Battery is a **stand-in** measurement: F7.k ("on the IRA watch") stays blocked.

## B. Connected engineering session

Within the server's life (1 to 5 hours): check-ins, AI conversations, sensor synchronisation, Help, synthetic fall,
alert acknowledgement, recovery from a connection failure.

**Procedure.** Start the server for **5** hours. With the watch worn, run, in order: two check-ins answered by voice
(test 9 of `ANDROID_PHONE_FIRST_TEST_GUIDE.md`), two **Talk to IRA** conversations, 30 minutes of worn sensor sync,
one **Help** acknowledged from the dashboard and closed, one synthetic fall (answered, then unanswered), then
connectivity off for 3 minutes and on again with a queued Help (tests 15 and 16). Write one `session.json`:

```json
{"server_hours": 3.5,
 "steps": {"checkins_answered": "pass", "ai_conversations": "pass", "sensor_sync": "pass",
           "help_acknowledged": "pass", "synthetic_fall_alert": "pass", "connection_loss_recovered": "pass"}}
```

**Judge.** `python3 scripts/device/endurance_check.py B --session session.json`. A step may be `pass`, `fail` or `not run`.
**Pass** needs all six `pass` and `server_hours` of 5 or less. Anything `not run` is `incomplete`; a fail is a fail.

**Known limitations.** The free tunnel can delay the live "on the way" message; that is a fail for that step, not a pass
(`docs/evidence/device/TUNNEL_CHOICE.md`). AI conversations use the fake model on the test server unless the owner
runs a real one; the conversation's quality is measured separately (`docs/ai/conversation/`).

## C. Continuous 24-hour connected endurance

**Status: BLOCKED by infrastructure.** A genuine result needs a server that stays up for 24 hours **and** a watch worn
for the same 24 hours, observed together. No free environment available to the project does that:

- GitHub-hosted jobs stop at 6 hours; the project does not bypass that limit (`docs/evidence/COMPUTE_RESOURCES.md`).
- The agent's build container stops its daemons when idle and is reclaimed after inactivity.
- The owner's personal Mac is ruled out (storage).
- A rented server needs money (G1.e, G4.d) and the owner's approval; **nothing has been bought**. No free tier was
  signed up to: an account is the owner's decision (see `docs/launch/FOUNDER_HANDOVER.md`, section B).

**Procedure, ready for the day a persistent authorised server exists** (the same stack as the test server, by
`docs/evidence/soak/HOW_TO_RUN_24H.md`): run the stack on a host that stays up; record an external health probe every
5 minutes to `server_health.json` (`{"samples": [{"at": "<UTC ISO>", "up": true}, …]}`); start diagnostics on the watch **after** the
first probe; wear the watch for 24 hours with the workload of test B once in the day; stop diagnostics **before** the last probe.

**Judge.** `python3 scripts/device/endurance_check.py C --start start.json --end end.json --server-log server_health.json --environment persistent`.
**Pass** needs: test A's criteria on the watch; the server log covering the **whole** watch observation (within 10 minutes at
each end); server uptime at least **99 %** of samples; no hole in the log longer than **10 minutes**. On a CI runner (the default
`--environment ci-runner`) the checker answers `blocked` whatever it is given.

**Never** combine A and B into C. The checker has no input that can do that, and `tests/readiness/test_endurance_check.py`
asserts it.

## Free, legitimately available operational testing already on the repository

| Check | Status | Where |
|---|---|---|
| Server memory over a 1-hour wall-clock soak (1.996 % an hour against a 5 % limit) | run, passed | `docs/evidence/soak/WALLCLOCK_1H_ROUND9.md` |
| A 5.5-hour wall-clock soak on a free runner | available, **not run in this programme** (manual workflow `soak.yml`; the founder or a maintainer presses it) | `.github/workflows/soak.yml` |
| 24-hour simulated day (minutes, not a real day) | run earlier; not a 24-hour result | `scripts/soak_24h.py` |
| 24-hour wall-clock soak (G2.e) | **blocked: infrastructure** | `docs/evidence/soak/HOW_TO_RUN_24H.md` |
