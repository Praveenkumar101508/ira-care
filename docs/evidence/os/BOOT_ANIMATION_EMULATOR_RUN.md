# The boot animation, shown by Android's own player on an emulator (E2.f)

Run: <https://github.com/Praveenkumar101508/ira-care/actions/runs/46343479580/job/141600304738>
(`boot-animation.yml`, called by `os-checks.yml` on #141), 30 November 2026. Plain AOSP x86_64 image,
API 34 (`default` target, userdebug), writable system, boot animation left on.
Script: `scripts/emulator/boot_animation_check.py`.

| Step | Result |
|---|---|
| `bootanimation.zip` built from its specification (`os/scripts/make_bootanimation.py`) | 1,558,756 bytes, 79 reference frames (all-black fade-in frames excluded) |
| System remounted writable | verity disabled, overlayfs, "Remount succeeded" |
| Installed at `/system/media/bootanimation.zip` | `-rw-r--r-- root root 1558756` |
| Rebooted; screen captured while `init.svc.bootanim` was `running` | 7 captures, **all 7 match an IRA frame**; best `part0/00022.png` at 16.9 s, mean difference **0.0** over the mark's bright pixels (threshold 30) |
| Negative control: the home screen after boot | mean difference 85.47: not the animation |

**How the match is made.** The frames are about 90 % black. A whole-frame comparison would therefore
let a black screen pass, so each capture's centre is compared with every frame over that frame's
bright pixels only (R+G+B > 300). On synthetic screens, black, grey and white score 57 to 125 and the
animation 0 to 4 (`test_boot_animation_check.py`).

**What this shows.** The specification produces a boot animation that Android's `bootanimation`
service loads and draws, frame for frame. **What it does not show.** IRA CARE OS's own image booting
needs an AOSP build host (E6.c), and the round watch panel is not exercised either: this is a phone
emulator.
