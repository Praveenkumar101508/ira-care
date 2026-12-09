# One visual language: watch, dashboard, family app

What a family sees should look like one product whichever screen it is on. This page says how,
in plain words, and names the file each app reads its values from. `DESIGN_SYSTEM.md` holds the
colour and type tables for the dashboard and the family app; this page adds the watch and the
rules that hold across all three. A change to a shared value is made in every app's token file or
not at all.

| App | Token file | Checked by |
|---|---|---|
| Carer dashboard | `dashboard/src/app/globals.css` (`:root` variables) | `accessibility.test.tsx`, `no_developer_words.test.ts` |
| Family app | `mobile/src/appearance/theme.ts` | `appearance.test.ts`, `no_developer_words.test.ts` |
| Watch | `watch/app/src/main/java/care/ira/watch/ui/WatchTokens.kt` | `AccessibilityTest.kt` (source rules), the emulator journey |

## Colours mean the same thing everywhere

| Meaning | Dashboard / family app | Watch (dark face) | Used for |
|---|---|---|---|
| ok | `--ok` `#2E7D32` | `WatchTokens.Ok` `#2E7D32` | I'm OK, Done, Keep paired, "all well" |
| sos | `--sos` `#B3261E` (dark `#D32F2F`) | `WatchTokens.Sos` `#D32F2F` | Help, a fall, an open SOS |
| urgent | `--urgent` `#B35C00` | `WatchTokens.Urgent` `#B35C00` | Not OK, needs attention soon |
| notice | `--notice` `#2F5D8A` | `WatchTokens.Notice` `#2F5D8A` | Talk, Later, ordinary actions, links |
| grey | `--fill-muted` | `WatchTokens.Grey` `#4F5B55` | About, Back, Unpair, Not today |
| text / muted | `--text` / `--muted` | `WatchTokens.Text` / `Muted` | words / secondary words |

A green button is always the reassuring answer; a red one always calls people; orange is "look
at this, not an emergency"; blue is ordinary. No app uses a colour for a fifth meaning. Status is
never colour alone: every pill and button carries its word.

## Text and targets

| | Dashboard | Family app | Watch |
|---|---|---|---|
| Smallest text | 16 px body, 14 px in pills | 16 px body × the person's scale (0.85–1.6) | 14 sp (`TextBody`); 16 sp for the main line |
| Headings | 18–24 px | 20–24 px | 16 sp main line; the fall countdown is in the main line ("Help in 25 s"); the time is a 14 sp line under the actions |
| Smallest target | 40 × 40 px | 44 × 44 px | 44 dp tall, full width (`Target`); I'm OK and Help 48 dp (`BigTarget`); I'm OK in a fall 56 dp. Help is always on screen without scrolling (a 1.2\" face is about 227 dp across) |
| Edge | 16–20 px page padding | 16–20 px | 14 dp sides, 30 dp top and bottom: nothing on the round edge; every screen scrolls |

## The watch screens (3b)

One screen at a time; each shows the one thing that matters now and at most three actions above
the fold. The main line is always `FaceText.main`, so what is spoken, shown and checked by the
emulator journey is one sentence.

| Screen | Shows | Actions |
|---|---|---|
| Quiet face | one status line ("All well", "No connection…", a visit), IRA's caption; the time and date under the actions | I'm OK (ok, big), Help (sos, big), Talk to IRA (notice), all on screen; below the fold Unpair watch…, About (grey) |
| Check-in question | the question, large, read aloud | I'm OK (big); Not OK (urgent) → "Do you want help?" → Yes, send help (sos) / No, but I'm not OK (urgent) / Back; Help |
| Reminder | the reminder | Done (ok, big), Later (notice), Not today (grey, medication and hydration only); Help |
| Help request | the server's word (received, who is on the way, arrived, resolved); under I'm OK and Help, what happens next and "Help sent at 16:05"; two soft taps when the news changes | I'm OK (never cancels help), Help, Talk |
| Fall countdown | "Did you fall? Are you OK? Help in N s" (the seconds are in the line) | I'm OK, the tallest button on the watch; Help under it, both on screen |
| Pairing | the code to type on the dashboard, large; or the box to type a code | Pair (ok), Keyboard (notice), Test server… (debug builds) |

Help sends on a tap, as before: a hold-to-send gesture was considered and left out, because a
person on the floor may manage one tap and not a hold, and the server asks before escalating
anyway (D-034). The watch does not know when the next check-in is, so the face does not promise
one.

## Words

Plain, short, true. No "API", "token", raw identifiers, "tier N", enum values or JSON on any
screen (`no_developer_words` tests on the dashboard and the family app). The watch says only what
the server has confirmed: "Help request received." is the server's word, never the watch's guess,
and "I'm OK" never claims to cancel help. Empty states say what is true and what to do next
("No alerts open. IRA checks in at 4 pm."), never a bare "No data".

## Accessibility

Every control has a label a screen reader says in full; the main line of the watch is a live
region; headings are headings; focus is visible; reduced motion and more contrast are honoured;
the watch vibrates gently, never startlingly, and only when the news changes. The watch rules are
checked on the source (`AccessibilityTest.kt`) and on the running emulator (touch targets,
unlabelled controls) because there is no instrumentation device in CI; a real screen-reader pass
on the Galaxy Watch 4 is on the owner's list (`docs/launch/OWNER_TODO.md`).
