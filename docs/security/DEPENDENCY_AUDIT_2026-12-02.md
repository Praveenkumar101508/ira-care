# Dependency vulnerability audit, 2 December 2026

Run in the build container against the repository at `main` after pull request 199.

| Scope | Tool | Result |
| --- | --- | --- |
| Backend API image (`supracloud-jarvis/ira/requirements-api.txt`) | `pip-audit` | **No known vulnerabilities** |
| Backend test tooling (`requirements-test.txt`) | `pip-audit` | 1 package: `pytest` 8.3.3, PYSEC-2026-1845 (fixed in 9.0.3) |
| Full backend set (`requirements.txt`) | `pip-audit` | Not audited: its CPU-only `torch` wheel comes from download.pytorch.org, which the build environment's network refuses. The API image does not install it. |
| Carer dashboard (`dashboard`, production dependencies) | `npm audit --omit=dev` | **0** |
| Family phone app (`mobile`, production dependencies) | `npm audit --omit=dev` | 3 packages: 1 critical, 1 high, 1 low |

## The findings, and what was done

**`pytest` 8.3.3 (test tool only; never in an image or an app).**
- The fix is 9.0.3. `pytest-asyncio` 0.24.0, which the suite uses, requires `pytest<9`.
- So the upgrade means a major `pytest-asyncio` upgrade as well, and its event-loop changes touch the whole backend
  suite.
- Left as it is, recorded here; it is a change of its own, with the suite run in CI before and after.

**Phone app, `cross-spawn` (critical): command injection on Windows when spawning batch files (GHSA-ghv9-86vm-4v8m).**
- It arrives through Expo's command-line tooling, which runs at build time.
- It is not in the app bundle, and the builds run on Linux and macOS runners.

**Phone app, `tar` through `@expo/cli` (high): symlink containment and stuck sync extraction.**
- Again build-time tooling, extracting archives the build downloads.
- The fix requires Expo 58, a major upgrade from 52.

**Phone app, `node-forge` (low).**
- Used by the Expo dev server for local certificates; not in the app bundle.

`npm audit fix` (non-breaking) was tried on the phone app and **reverted**:
- it rewrote 8,702 lines of `package-lock.json`;
- it still left 6 advisories, adding 2 moderate ones;
- churn of that size in the lockfile risks the Android and iOS native builds more than the build-time advisories
  do.

The right change is the Expo 52 to 58 upgrade, run through the phone emulator and iOS simulator journeys as a
pull request of its own.

## Not covered here

- The watch app's Gradle dependencies: no offline vulnerability database in the container.
- Container base images: built and checked in CI (`docs/security/sbom`).
- An independent penetration test (C-22.d): it needs a qualified tester.
