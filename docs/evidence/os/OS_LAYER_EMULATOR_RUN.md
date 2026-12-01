# The watch app as a privileged system app on an Android emulator (E2.b, round 13)

`scripts/emulator/os_layer_check.py`, run by `.github/workflows/os-layer.yml` (called from
`os-checks.yml`) on a standard GitHub runner. Pull request #155, job
[142305935158](https://github.com/Praveenkumar101508/ira-care/actions/runs/46548647303/job/142305935158), head
`3715732`. The same checks passed in the two earlier runs on that pull request.

What the run did: remounted a stock Android emulator's system partition, put the watch APK at
`/system/priv-app/IraWatch/` with the repository's privileged-permission allowlist
(`privapp-permissions-care.ira.watch.xml`), and rebooted with `ro.control_privapp_permissions=enforce`.
Under `enforce` a privileged app that asks for a privileged permission missing from its allowlist stops the
boot, so a successful boot is itself part of the check.

| Step | Result |
| --- | --- |
| An ordinary install gets no first-boot grant (negative control) | passed: none granted |
| System partition remounted | passed |
| Booted with the files, `control_privapp_permissions` = `enforce` | passed, boot completed after 18.5 s |
| Installed as a privileged system app | passed: `/system/priv-app/IraWatch/IraWatch.apk`, flags `PRIVILEGED SYSTEM` |
| No privileged permission outside the allowlist | passed: no violations |
| First-boot grants applied and revocable (E2.c) | **not checked**: the default-permission policy did not run on this emulator (a reboot, `pm reset-permissions` and the fingerprint-change path were all tried). Recorded, not passed. |

What it does not show: a stock emulator image, not IRA CARE OS built from source (E2.h); and E2.c, above.
