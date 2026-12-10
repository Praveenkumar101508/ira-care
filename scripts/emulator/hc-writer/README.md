# Health Connect test data (emulator only)

A tiny app that writes one fixed set of **sample** readings into Health Connect on a phone emulator, so the
phone journey (`scripts/emulator/phone_smoke.py`, step `health_connect_read`) can check that the family app's
"My health" screen reads and shows them. It is never shipped, never installed on a real phone, and never part
of the family app: IRA only reads from Health Connect.

Built in CI with the watch's Gradle wrapper: `watch/gradlew -p scripts/emulator/hc-writer assembleDebug`.
Run with `am start -W -n care.ira.testdata.healthconnect/.WriteActivity`; it logs `IRA_HC_WRITER wrote <n>`
or `IRA_HC_WRITER failed: <reason>` and closes. The values are in `SAMPLE` in `phone_smoke.py` and in
`WriteActivity.kt`; change both together.
