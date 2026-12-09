'use client';

import Link from 'next/link';
import { useCallback } from 'react';
import { Count, OperatorPage } from '@/components/Operator';
import type { Api } from '@/lib/api';
import { PAGE_ORDER, PAGE_PATHS, PAGE_WORDS, healthLine, healthTone, type Health, type Organisations } from '@/lib/operator';

const WHAT: Record<string, string> = {
  organisations: 'Each care home and family: plan, care teams, people, watches, staff and open alerts.',
  fleet: 'Every watch: model, app version, last sync, battery, and the ones in trouble first.',
  health: 'The database, the message store, the jobs, open help alerts by age and deliveries.',
  updates: 'App versions in use and the watch OS releases with their rollout.',
  support: 'Find an organisation by name or a member’s e-mail address, with a recorded reason.',
  audit: 'What every operator looked at, and why.',
};

/** The operator console's front page: one line of health and the way to each page (D-137). */
export default function OperatorOverviewPage() {
  const load = useCallback(async (api: Api) => { const [h, o] = await Promise.all([api.operatorHealth(), api.operatorOrganisations()]); return { h, o }; }, []);
  return (
    <OperatorPage title="Operator console" intro="For the people who run IRA CARE. Numbers across every organisation; never a person's record." load={load}>
      {({ h, o }: { h: Health; o: Organisations }) => (
        <>
          <p className={`card ${healthTone(h) === 'ok' ? '' : 'error'}`} data-testid="health-line" role="status">{healthLine(h)}</p>
          <div className="row" data-testid="totals">
            <Count label="Organisations" value={o.totals.organisations} />
            <Count label="Care teams" value={o.totals.care_teams} />
            <Count label="People looked after" value={o.totals.people_active} />
            <Count label="Watches paired" value={o.totals.watches_paired} />
            <Count label="Open alerts" value={o.totals.open_alerts} tone={o.totals.open_alerts ? 'urgent' : 'ok'} />
          </div>
          <div className="grid">
            {PAGE_ORDER.map((p) => (
              <Link key={p} href={PAGE_PATHS[p]} className="card" data-testid={`go-${p}`}>
                <strong>{PAGE_WORDS[p]}</strong>
                <p className="muted" style={{ margin: '4px 0 0' }}>{WHAT[p]}</p>
              </Link>
            ))}
          </div>
        </>
      )}
    </OperatorPage>
  );
}
