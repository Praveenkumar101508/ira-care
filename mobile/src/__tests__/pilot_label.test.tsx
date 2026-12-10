import React from 'react';
import renderer from 'react-test-renderer';
import { ThemeProvider } from '../appearance/ThemeContext';
import { DEFAULT_APPEARANCE } from '../appearance/theme';
import { PILOT_LABEL, pilotBuild } from '../pilotBuild';
import { SettingsTab } from '../shell/SettingsTab';
import appJson from '../../app.json';

/**
 * A pilot build of the app says "Trial, not for sale" in Settings (D-144), and no other build does.
 * The flag comes from app.json (expo.extra.pilotBuild), which `scripts/release/version.py --pilot` sets.
 */
const settings = (pilot: boolean) => (
  <ThemeProvider appearance={DEFAULT_APPEARANCE}>
    <SettingsTab appearance={DEFAULT_APPEARANCE} onAppearance={() => {}} experience="family" circle={[]} consents={null} pushRegistered={false}
      onRegisterPush={() => {}} username="u@example.org" server="https://care.example.org" onSignOut={() => {}} onPairWatch={() => {}} onOpenCare={() => {}} onPickPhoto={async () => null}
      pilotBuild={pilot} />
  </ThemeProvider>
);

test('a pilot build shows the label at the top of Settings', () => {
  const r = renderer.create(settings(true));
  const label = r.root.findAll((n) => n.props.testID === 'pilot-label' && typeof n.type === 'string');
  expect(label.length).toBe(1);
  expect(JSON.stringify(r.toJSON())).toContain(PILOT_LABEL);
});

test('every other build shows nothing about a trial (negative control)', () => {
  const r = renderer.create(settings(false));
  expect(r.root.findAll((n) => n.props.testID === 'pilot-label' && typeof n.type === 'string').length).toBe(0);
  expect(JSON.stringify(r.toJSON())).not.toContain('Trial');
});

test('the flag is read only as the boolean true, and the checked-in app.json has it off', () => {
  expect(pilotBuild({ pilotBuild: true })).toBe(true);
  expect(pilotBuild({ pilotBuild: 'true' })).toBe(false);
  expect(pilotBuild({ pilotBuild: 1 })).toBe(false);
  expect(pilotBuild(undefined)).toBe(false);
  expect(pilotBuild({})).toBe(false);
  expect((appJson as { expo: { extra: { pilotBuild: unknown } } }).expo.extra.pilotBuild).toBe(false);
  expect(PILOT_LABEL).toBe('Trial, not for sale');
});
