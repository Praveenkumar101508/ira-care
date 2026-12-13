/**
 * Which dashboard an account gets. One product, four audiences:
 *
 *   organisation  a care manager or care coordinator: every person cared for in THEIR care
 *                 organisation, and nobody in any other organisation (row-level security on the
 *                 server; this file never widens what the server returns).
 *   carer         a carer or clinician: the people whose circle they are in, plus the team pages.
 *   family        a relative or friend: only the person (or people) they were invited for.
 *   wearer        the person themself: only their own record.
 *
 * The deployment operator (us) is not an audience here: it is a separate grant the server checks
 * on every /admin route, and it adds the Operator links on top of whatever audience the account has.
 *
 * Hiding a link is a courtesy, not the control: every route on the server checks for itself, and a
 * person outside a caller's circle answers "not found".
 */
import type { Permissions } from './types';

export type Audience = 'organisation' | 'carer' | 'family' | 'wearer';

export interface Membership {
  id: string; person_id: string; person_name: string; role: string; relationship: string; display_name: string; tier: number;
}

/** GET /api/v1/care/me/experience */
export interface ExperienceResponse {
  experience: 'wearer' | 'family' | 'carer';
  can_manage: boolean;
  memberships: Membership[];
}

/**
 * The audience from what the server said. Seeing everyone (a care manager or a coordinator) wins,
 * because such an account may also be in one circle as family; then the person's own record; then
 * the server's experience. Unknown or missing answers fall to the narrowest view, never the widest.
 */
export function audienceFor(experience: ExperienceResponse | null, permissions: Permissions | null): Audience {
  if (permissions?.sees_everyone || experience?.can_manage) return 'organisation';
  if (experience?.experience === 'wearer') return 'wearer';
  if (experience?.experience === 'carer') return 'carer';
  return 'family';
}

export interface NavLink { href: string; label: string; testId?: string }

/** The main navigation for an audience. Family and the wearer get a short, personal menu. */
export function navFor(audience: Audience, extra: { plan?: boolean; research?: boolean; operator?: boolean } = {}): NavLink[] {
  const links: NavLink[] =
    audience === 'wearer' ? [{ href: '/', label: 'My health' }, { href: '/alerts', label: 'Alerts' }]
      : audience === 'family' ? [{ href: '/', label: 'Home' }, { href: '/alerts', label: 'Alerts' }]
        : [
          { href: '/', label: 'People' }, { href: '/alerts', label: 'Alerts' }, { href: '/visits', label: 'Visit plan' },
          { href: '/team', label: 'Caseload' }, { href: '/search', label: 'Search' },
        ];
  if (audience === 'organisation' && extra.plan) links.push({ href: '/billing', label: 'Plan' });
  if (audience === 'organisation' && extra.research) links.push({ href: '/research/heart', label: 'Research' });
  if (extra.operator) {
    links.push({ href: '/admin', label: 'Operator', testId: 'nav-operator' });
    links.push({ href: '/admin/devices', label: 'Deployment', testId: 'nav-deployment' });
  }
  return links;
}

/** Pages a family member or the wearer has no use for; they are sent home instead. */
const TEAM_ONLY = ['/visits', '/team', '/search', '/billing', '/research'];

export function pageAllowed(audience: Audience, pathname: string): boolean {
  if (audience === 'organisation' || audience === 'carer') return true;
  return !TEAM_ONLY.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/** How the account is described in the top bar, in a person's words. */
export function audienceWords(audience: Audience, memberships: Membership[] = []): string {
  const names = [...new Set(memberships.map((m) => m.person_name).filter(Boolean))];
  if (audience === 'wearer') return 'your own record';
  if (audience === 'family') return names.length === 1 ? `family of ${names[0]}` : names.length > 1 ? `family of ${names.length} people` : 'family';
  if (audience === 'carer') return 'carer';
  return 'care organisation';
}

/**
 * For family and the wearer, the one person to open straight away: the home page is their record,
 * not a list of one. Undefined when there is no single person (several, or none yet).
 */
export function singlePerson(audience: Audience, memberships: Membership[]): string | undefined {
  if (audience !== 'family' && audience !== 'wearer') return undefined;
  const ids = [...new Set(memberships.map((m) => m.person_id))];
  if (audience === 'wearer') {
    const self = memberships.find((m) => m.relationship.trim().toLowerCase() === 'self');
    return self?.person_id;
  }
  return ids.length === 1 ? ids[0] : undefined;
}
