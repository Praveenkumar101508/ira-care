# IRA CARE phone app (family and patient)

The phone app for the people around the person who wears the watch, and for the person themselves.
Expo and React Native, in TypeScript; one app for Android and iOS (`care.ira.family`).

- **Family and carers** see how the person is, get alerts as push notifications, acknowledge them
  ("I'm on my way"), follow visits and reminders, and pair a new watch with the
  six-character code it shows.
- **The person** can talk to IRA from their own phone, see their own readings (Health Connect on
  Android, patient mode, D-142) and choose who can see them, in plain words.

It signs in with the care server's own login, works within one care organisation at a time, and keeps
its session in the phone's secure storage. An alert's push says why it was sent and whether it reached
the phone.

## Layout

| Folder | What it holds |
| --- | --- |
| `src/api` | The care server client: sign-in, renewal, the care routes, the held alert stream |
| `src/screens` | Home, alerts, a person, talk, my health, pair a watch, join an organisation, sign-in, licences |
| `src/shell` | The tab bar, the home and settings tabs, the safe frame |
| `src/model` | Plain logic with no screen in it: alert words, reminders, visits, calm wording, formatting |
| `src/health` | The person's own readings from the phone's health store |
| `src/voice` | Speech in and out for Talk |
| `src/appearance` | Light, dark and high-contrast appearances, kept in step with the person's settings |
| `src/__tests__` | The tests (jest) |

## Build and test

```bash
cd mobile
npm ci
npm run typecheck
npm test
npm run android   # or: npm run ios
```

CI also builds the Android app, runs the signed-in journey on an Android phone emulator (Android 14
and 15), and builds and runs the app in the iOS simulator. The evidence is in
`docs/evidence/emulator/PHONE_EMULATOR_SMOKE.md` and `docs/evidence/builds/IOS_SIMULATOR.md`.

## What has not been done

The app has run only on emulators and the iOS simulator, not on a real phone. Push notifications need
the store accounts and keys that only the founders can set up.
