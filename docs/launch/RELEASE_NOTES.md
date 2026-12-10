# Release notes

One version for each release, shared by the watch app (Wear OS) and the phone app (IRA CARE family).
The number lives in the `VERSION` file at the root of the repository. Both apps take it from there:
the version name is the number itself, and Play's version code is MAJOR × 10000 + MINOR × 100 + PATCH,
worked out by `scripts/release/version.py`. The release workflow refuses to run unless this file has a
section for the version in `VERSION`.

A second upload of the same release (for example, after Play rejects a bundle) raises PATCH, because
Play never takes the same version code twice.

## 0.2.0

The first version meant for Google Play internal testing. Nothing has been uploaded yet.

- Watch (Wear OS, `care.ira.watch`): Help, the fall check with its countdown, the "I'm OK" check-in,
  reminders, Talk to IRA, the activity estimate, pairing by code. Blood oxygen only in builds made with
  the Samsung Health Sensor SDK, which this release is not (D-142).
- Phone (`care.ira.family`): sign-in, alerts with "I'm on my way", the person's care page, Talk, the
  watch set-up steps, and the wearer's own "My health" page (Health Connect, shared only if the person
  switches each kind on).
- The care server address is fixed at build time. Only a development build can be pointed at a test
  server.
