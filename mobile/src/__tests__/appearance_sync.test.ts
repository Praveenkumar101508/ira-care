import { APPEARANCE_SETTLE_MS, serverAppearanceApplies } from '../model/appearanceSync';

test('the server copy applies when nothing was changed on this phone', () => {
  expect(serverAppearanceApplies(1_000, null)).toBe(true);
});

test('a refresh that began before, or just after, a change here never undoes it', () => {
  // The button sweep of 9 December 2026: Light pressed, a refresh already on its way brought back Follow the phone.
  expect(serverAppearanceApplies(1_000, 2_000)).toBe(false);
  expect(serverAppearanceApplies(2_000 + 600, 2_000)).toBe(false);
});

test('once the change has had time to be stored, the server copy applies again (another phone may change it)', () => {
  expect(serverAppearanceApplies(2_000 + APPEARANCE_SETTLE_MS, 2_000)).toBe(true);
});
