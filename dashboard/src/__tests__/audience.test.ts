import { audienceFor, audienceWords, navFor, pageAllowed, singlePerson, type ExperienceResponse, type Membership } from '@/lib/audience';
import type { Permissions } from '@/lib/types';

const mum: Membership = { id: 'm1', person_id: 'p-mum', person_name: 'Margaret', role: 'family', relationship: 'daughter', display_name: 'Asha', tier: 1 };
const self: Membership = { id: 'm2', person_id: 'p-mum', person_name: 'Margaret', role: 'family', relationship: 'Self', display_name: 'Margaret', tier: 1 };
const perms = (over: Partial<Permissions> = {}): Permissions => ({
  role: 'member', label: 'Carer', who: '', sees_everyone: false, can_read: true, can_act: true, can_manage: false, actions: {}, ...over,
});
const exp = (experience: ExperienceResponse['experience'], memberships: Membership[] = [], can_manage = false): ExperienceResponse => ({ experience, memberships, can_manage });

describe('which dashboard an account gets', () => {
  test('a care manager or coordinator gets the organisation view, even if also in one circle as family', () => {
    expect(audienceFor(exp('carer', [], true), perms({ role: 'workspace_admin', can_manage: true, sees_everyone: true }))).toBe('organisation');
    expect(audienceFor(exp('family', [mum]), perms({ coordinator: true, sees_everyone: true }))).toBe('organisation');
  });
  test('the person themself, a carer and family', () => {
    expect(audienceFor(exp('wearer', [self]), perms())).toBe('wearer');
    expect(audienceFor(exp('carer', [mum]), perms())).toBe('carer');
    expect(audienceFor(exp('family', [mum]), perms())).toBe('family');
  });
  test('when the server cannot be asked, the narrowest view, never the widest', () => {
    expect(audienceFor(null, null)).toBe('family');
  });
});

describe('what each audience is offered', () => {
  const hrefs = (a: Parameters<typeof navFor>[0], extra = {}) => navFor(a, extra).map((l) => l.href);
  test('family and the wearer see no care-team pages', () => {
    for (const a of ['family', 'wearer'] as const) {
      expect(hrefs(a, { plan: true, research: true })).toEqual(['/', '/alerts']);
      for (const p of ['/visits', '/team', '/search', '/billing', '/research/heart']) expect(pageAllowed(a, p)).toBe(false);
      expect(pageAllowed(a, '/people/p-mum')).toBe(true);
      expect(pageAllowed(a, '/alerts')).toBe(true);
    }
  });
  test('only the organisation gets the plan and research; the operator links are a separate grant', () => {
    expect(hrefs('carer', { plan: true, research: true })).not.toContain('/billing');
    expect(hrefs('organisation', { plan: true, research: true })).toEqual(expect.arrayContaining(['/billing', '/research/heart', '/team', '/search']));
    expect(hrefs('family', { operator: true })).toEqual(expect.arrayContaining(['/admin', '/admin/devices']));
    expect(hrefs('organisation')).not.toContain('/admin');
  });
  test('family and the wearer open straight on their one person', () => {
    expect(singlePerson('family', [mum])).toBe('p-mum');
    expect(singlePerson('family', [mum, { ...mum, id: 'm3', person_id: 'p-dad', person_name: 'Ravi' }])).toBeUndefined();
    expect(singlePerson('wearer', [self])).toBe('p-mum');
    expect(singlePerson('organisation', [mum])).toBeUndefined();
    expect(audienceWords('family', [mum])).toBe('family of Margaret');
  });
});

