'use client';

import { useCallback } from 'react';
import { OperatorPage, OrganisationCard } from '@/components/Operator';
import type { Api } from '@/lib/api';
import type { Organisations } from '@/lib/operator';

/** Every care home and family, as numbers (D-137). */
export default function OrganisationsPage() {
  const load = useCallback((api: Api) => api.operatorOrganisations(), []);
  return (
    <OperatorPage title="Organisations" intro="Each care home and family, with its plan, care teams, people, watches, staff and open alerts. No person's name appears here." load={load}>
      {(o: Organisations) => (
        <>
          <p className="muted" data-testid="org-count">{o.totals.organisations} {o.totals.organisations === 1 ? 'organisation' : 'organisations'}, {o.totals.care_teams} care {o.totals.care_teams === 1 ? 'team' : 'teams'}.</p>
          {o.organisations.map((org) => <OrganisationCard key={org.tenant_id} o={org} />)}
        </>
      )}
    </OperatorPage>
  );
}
