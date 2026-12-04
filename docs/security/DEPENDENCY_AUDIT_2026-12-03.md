# Dependency vulnerability audit, 3 December 2026

Run in the build container against `main` after pull request 220, and again after the changes below. Follows
`DEPENDENCY_AUDIT_2026-12-02.md`, which left two findings open.

| Scope | Tool | Before | After |
| --- | --- | --- | --- |
| Backend API image (`supracloud-jarvis/ira/requirements-api.txt`) | `pip-audit` | No known vulnerabilities | unchanged |
| Backend test tooling (`requirements-test.txt`) | `pip-audit` | `pytest` 8.3.3, PYSEC-2026-1845 | **No known vulnerabilities** (pull request 216: `pytest` 9.2.0, `pytest-asyncio` 1.5.0) |
| Carer dashboard (`dashboard`) | `npm audit` (all and `--omit=dev`) | 0 | 0 |
| Family phone app (`mobile`) | `npm audit` (all and `--omit=dev`) | 3 packages: 1 critical, 1 high, 1 low | **0** |

## What was done

**Backend test tooling.** Pull request 216 upgraded `pytest` to 9.2.0 with `pytest-asyncio` 1.5.0. The unit,
database and lint jobs passed on the new pair; one database suite's teardown needed the ledger-recording fixture it
had relied on by accident, and that was fixed in the same pull request without touching the append-only ledger.

**Phone app.** The 2 December audit expected these three to need the Expo 52 to 58 upgrade. They did not: each is
a transitive package of Expo's build-time tooling that npm `overrides` can pin, which is how `tar` 7 and
`image-size` 2 were already handled. This is a controlled change: the lockfile moves 142 lines (the `npm audit fix`
attempt on 2 December moved 8,702 and was reverted).

| Package | Advisory | Was | Now | Where it runs |
| --- | --- | --- | --- | --- |
| `tar` | GHSA-25mm-r35j-6hgm and 19 others (symlink containment, PAX header parsing, stuck and crashing extraction), all fixed in 8.0.0 to 8.0.2 | 7.5.23 (override) | **8.1.2** (override) | `@expo/cli`, unpacking archives at build time; not in the app bundle |
| `cross-spawn` | GHSA-ghv9-86vm-4v8m, command injection on Windows when spawning batch files | 7.0.6 and 6.0.6 (two copies) | **7.1.2** (one copy, override) | Expo and Metro tooling; builds run on Linux and macOS runners |
| `node-forge` | GHSA-w73w-hhm4-q25p, RSA multi-prime keys read as two-prime | 1.4.3 | **1.4.4** (override) | the Expo dev server's local certificates; not in the app bundle |

`tar` 8 changed its API: `extract()` now takes the archive as an `input` stream and returns a promise, where
version 7 returned the writable to pipe into. Expo SDK 52's command line pipes a template download into
`tar.extract(...)`, so `expo prebuild` would have failed to unpack its project template. The existing
`patches/@expo+cli+0.22.28.patch` (patch-package) was extended to extract from the hashing stream with the new
call; the file-based fallback in Expo's `tar.js` needed no change. `tar` 8 also requires Node 22, which every
workflow that builds the phone app already uses.

**How it was verified here.**

- `mobile/src/__tests__/build_tooling_overrides.test.ts` is the guard for exactly this: it asserts the pinned
  versions, that Metro still sizes an image asset, and that Expo's extractor unpacks a real tarball with the
  template renames `prebuild` relies on. It failed on the first attempt (the unpatched extractor threw
  `extract needs input or file`), which is what it is for; it passes with the patch. Its own tarball is now written
  with `createSync`, since `create()` is also asynchronous in `tar` 8.
- The phone app's 98 unit tests pass and `tsc --noEmit` is clean.
- The Android phone emulator and iOS simulator journeys run on the pull request; they build the app with the
  patched tooling, which is where `prebuild` runs for real.

## Not covered here

- The watch app's Gradle dependencies: no offline vulnerability database in the container (unchanged).
- The full backend set (`requirements.txt`): its CPU-only `torch` wheel comes from download.pytorch.org, which the
  build environment's network refuses (unchanged). The API image does not install it.
- Container base images: built and checked in CI (`docs/security/sbom`).
- An independent penetration test (C-22.d): it needs a qualified tester.
- The Expo 52 to 58 upgrade itself is no longer needed for these advisories. It remains a future maintenance item,
  not a security one.
