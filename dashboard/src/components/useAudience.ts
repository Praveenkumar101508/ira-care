'use client';

import { useEffect, useState } from 'react';
import { Api } from '@/lib/api';
import { audienceFor, type Audience, type ExperienceResponse, type Membership } from '@/lib/audience';
import type { StoredSession } from '@/lib/session';
import type { Permissions } from '@/lib/types';

export interface AudienceState { audience: Audience; memberships: Membership[]; permissions: Permissions | null }

/** Asked once per sign-in and kept in memory only (never in storage): a new token asks again. */
const known = new Map<string, Promise<AudienceState>>();

export function forgetAudiences(): void { known.clear(); }

function ask(session: StoredSession): Promise<AudienceState> {
  const key = `${session.baseUrl}|${session.accessToken}`;
  let p = known.get(key);
  if (!p) {
    const api = new Api(session);
    p = Promise.all([
      api.experience().catch((): ExperienceResponse | null => null),
      api.permissions().catch((): Permissions | null => null),
    ]).then(([experience, permissions]) => ({
      audience: audienceFor(experience, permissions),
      memberships: experience?.memberships ?? [],
      permissions,
    }));
    known.set(key, p);
  }
  return p;
}

/** Which dashboard this account gets. Null until the server has answered. */
export function useAudience(session: StoredSession | null): AudienceState | null {
  const [state, setState] = useState<AudienceState | null>(null);
  useEffect(() => {
    if (!session) { setState(null); return; }
    let gone = false;
    void ask(session).then((s) => { if (!gone) setState(s); });
    return () => { gone = true; };
  }, [session]);
  return state;
}
