# Device results: how they are filed

`RESULTS_TEMPLATE.json` is the form for one run of `docs/device/GALAXY_WATCH4_TEST_GUIDE.md`. One
row per checklist item (D1 to D17), `result` one of `pass`, `fail`, `not run`, with notes and the
attachments' file names, plus the measurements the diagnostics report gives.

A completed run is filed as `docs/evidence/device/galaxy_watch4_<YYYY-MM-DD>/`:

- `results.json`: the filled template;
- `diagnostics_<time>.json`: every diagnostics report from the run (no personal data by design:
  `watch/app/src/debug/java/care/ira/watch/debug/DeviceDiagnostics.kt`);
- `D<nn>_<what>.png`: the screenshots named in the checklist;
- `RESULTS.md`: a short summary written from `results.json`: what passed, what failed and why,
  what each requirement's status becomes under the rules in the guide's section 6.

Then `STATUS.md` (the watch row and "Not done, and why"), `docs/progress/requirements.json`
(stand-in `device` evidence only) and `docs/trl/TRL_ASSESSMENT.md` are updated from it, in the
same pull request. **No folder exists yet: no physical-device run has happened.**
