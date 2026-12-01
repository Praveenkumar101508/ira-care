# Raw wrist PPG on the watch (F3.d): what is built, and what needs a watch

1 December 2026.

**Why it matters.** IRA Care Heart's learned selector reads raw PPG
(`supracloud-jarvis/ira/care/heart_learned.py`; research only, never an alarm, `MODEL_CARD.md`).
Standard Wear OS gives apps a finished heart rate, not the PPG signal. So F3.d, "learned candidate
selection shipped in the product", needs a watch that gives apps raw PPG.

## Built and tested (no SDK, no watch)

`watch/app/src/main/java/care/ira/watch/sensors/ppg/RawPpg.kt`, tested by `RawPpgTest` on the JVM:

- **`RawPpgSource`**: the provider interface, with an explicit capability: `NONE` (the default on
  every standard watch: it says so and delivers nothing), `SIMULATED`, `REPLAY` (recorded sessions,
  tests) and `VENDOR_SDK` (reserved for a vendor adapter; not built).
- **`PpgWindowBuffer`**: timestamped samples become the estimator's input, 8 s of PPG with the wrist
  accelerometer every 2 s. A window is refused on a gap, a rate out of range, non-finite values, a
  flat or saturated signal, missing motion data or samples out of order: the server estimator's own
  rejections, applied on the watch so a bad window never leaves it.
- **`PpgConsentGate`**: raw PPG passes only with the person's research consent, which is off by
  default. Withdrawing consent forgets anything buffered.

## The route to real PPG before the IRA watch: Samsung Health Sensor SDK

From Samsung's developer documentation, read by the owner on 1 December 2026:

- the SDK gives apps raw PPG and other sensor signals on supported Galaxy Watch models;
- development and debugging use the watch's **developer mode** and need no partnership;
- **distributing** an app that uses the SDK needs Samsung's partner approval;
- it does **not** run on emulators;
- its measurements are for **wellness, not diagnosis**.

What is needed, and is not in this repository:

1. A supported Galaxy Watch.
2. The owner's acceptance of the SDK's licence terms when it is downloaded.
3. A `VENDOR_SDK` adapter that implements `RawPpgSource` with the SDK's tracker, kept in an optional
   build flavour. The production build must not depend on it, and the SDK's binaries are not
   committed (no redistribution right is assumed).

Until a watch gives real PPG, F3.d stays blocked. Simulation does not complete it, and the register
says so.
