import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import { WhoCanSee } from '@/components/WhoCanSee';
import type { AccessSummary } from '@/lib/types';
import { authorityWords } from '@/lib/words';

/**
 * Who can see a person is said in plain words, access is taken away only after a confirmation
 * that names the person, and consent to monitoring is recorded with who in law gave it (D-157).
 */
const summary = (consent: AccessSummary['monitoring_consent']): AccessSummary => ({
  person: { id: 'p1', display_name: 'Praveen Kamineti', preferred_name: 'Praveen', status: 'active' },
  summary: "2 people in Praveen's care circle, the care service's managers and 1 care coordinator can see Praveen's alerts and summaries. A watch is paired. Monitoring consent is on file.",
  circle: [
    { member_id: 'm1', display_name: 'Sravani', relationship: 'daughter', role: 'family', tier: 1, active: true, account: 'signed in', words: "Sravani (daughter) can see Praveen's alerts and summaries as family." },
    { member_id: 'm2', display_name: 'Uday', relationship: 'son', role: 'family', tier: 2, active: false, account: 'invited, not yet accepted', words: 'Uday (son) no longer has access.' },
  ],
  staff: [{ user_id: 'u1', display_name: 'Meera', role: 'coordinator', words: 'Meera (care coordinator) sees everyone the service looks after, including Praveen.' }],
  staff_roles_words: ['Care managers of the service see everyone it looks after.'],
  monitoring_consent: consent,
  watch_paired: true,
});
const given = { consent_id: 'c1', current: true, granted_by: 'legal_representative', granted_by_name: 'Sravani', authority: 'lasting_power_of_attorney', authority_reference: 'LPA-123', recorded_at: new Date(Date.now() - 86400_000).toISOString(), revoked_at: null };

test('every reader is named in plain words, and only an active member can have access removed', () => {
  render(<WhoCanSee summary={summary(given)} manage busy={false} onRemoveMember={vi.fn()} onWithdrawConsent={vi.fn()} onRecordConsent={vi.fn()} />);
  expect(screen.getByTestId('access-summary-line')).toHaveTextContent("2 people in Praveen's care circle");
  expect(screen.getByTestId('sees-m1')).toHaveTextContent("Sravani (daughter) can see Praveen's alerts and summaries as family.");
  expect(screen.getByTestId('sees-m2')).toHaveTextContent('Uday (son) no longer has access.');
  expect(screen.getByText(/Meera \(care coordinator\) sees everyone/)).toBeInTheDocument();
  expect(screen.getAllByRole('button', { name: 'Remove access' })).toHaveLength(1);
  expect(screen.getByTestId('monitoring-consent')).toHaveTextContent('Consent to monitoring given by their attorney under a Lasting Power of Attorney (reference LPA-123), Sravani');
  expect(screen.queryByTestId('record-monitoring')).toBeNull();
});

test('removing access asks first, names the person, and can be called off', async () => {
  const onRemove = vi.fn(async () => ({}));
  render(<WhoCanSee summary={summary(given)} manage busy={false} onRemoveMember={onRemove} onWithdrawConsent={vi.fn()} onRecordConsent={vi.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: 'Remove access' }));
  expect(screen.getByRole('alertdialog')).toHaveTextContent("Remove Sravani's access to Praveen?");
  fireEvent.click(screen.getByRole('button', { name: 'Keep things as they are' }));
  expect(screen.queryByRole('alertdialog')).toBeNull();
  expect(onRemove).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Remove access' }));
  fireEvent.click(screen.getByTestId('confirm-yes'));
  await waitFor(() => expect(onRemove).toHaveBeenCalledWith('m1'));
});

test('withdrawing consent to monitoring asks first and says monitoring pauses', async () => {
  const onWithdraw = vi.fn(async () => ({}));
  render(<WhoCanSee summary={summary(given)} manage busy={false} onRemoveMember={vi.fn()} onWithdrawConsent={onWithdraw} onRecordConsent={vi.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: 'Withdraw consent to monitoring' }));
  expect(screen.getByRole('alertdialog')).toHaveTextContent('Monitoring is paused at once');
  fireEvent.click(screen.getByTestId('confirm-yes'));
  await waitFor(() => expect(onWithdraw).toHaveBeenCalledWith('c1'));
});

test('without consent the page says a watch cannot be paired, and consent is recorded with who in law gave it', async () => {
  const onRecord = vi.fn(async () => ({}));
  render(<WhoCanSee summary={summary(null)} manage busy={false} onRemoveMember={vi.fn()} onWithdrawConsent={vi.fn()} onRecordConsent={onRecord} />);
  expect(screen.getByTestId('monitoring-consent')).toHaveTextContent('No consent to monitoring is recorded. A watch cannot be paired until');
  const button = screen.getByRole('button', { name: 'Record consent to monitoring' });
  expect(button).toBeDisabled();
  expect(screen.queryByLabelText('Document reference')).toBeNull();
  fireEvent.change(screen.getByLabelText('Who agreed'), { target: { value: 'court_deputy' } });
  fireEvent.change(screen.getByLabelText('Name of who agreed'), { target: { value: 'Uday' } });
  fireEvent.change(screen.getByLabelText('Document reference'), { target: { value: 'ORDER-9' } });
  fireEvent.click(screen.getByRole('checkbox'));
  expect(button).toBeEnabled();
  fireEvent.click(button);
  await waitFor(() => expect(onRecord).toHaveBeenCalledWith({ kind: 'monitoring', granted: true, granted_by: 'legal_representative', granted_by_name: 'Uday', authority: 'court_deputy', authority_reference: 'ORDER-9' }));
});

test('a withdrawn consent is said as withdrawn, and a reader who cannot manage is offered no buttons', () => {
  render(<WhoCanSee summary={summary({ ...given, current: false, revoked_at: new Date().toISOString() })} manage={false} busy={false} onRemoveMember={vi.fn()} onWithdrawConsent={vi.fn()} onRecordConsent={vi.fn()} />);
  expect(screen.getByTestId('monitoring-consent')).toHaveTextContent('Consent to monitoring was withdrawn');
  expect(screen.queryAllByRole('button')).toHaveLength(0);
});

test("the server's refusal is shown as it is", async () => {
  render(<WhoCanSee summary={summary(given)} manage busy={false} onRemoveMember={vi.fn(async () => { throw new Error('Member not found.'); })} onWithdrawConsent={vi.fn()} onRecordConsent={vi.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: 'Remove access' }));
  fireEvent.click(screen.getByTestId('confirm-yes'));
  expect(await screen.findByRole('alert')).toHaveTextContent('Member not found.');
});

test('who in law gave a consent is spelt out', () => {
  expect(authorityWords({ granted_by: 'person' })).toBe('the person');
  expect(authorityWords({ granted_by: 'legal_representative' })).toBe('their legal representative');
  expect(authorityWords({ granted_by: 'legal_representative', authority: 'court_deputy', authority_reference: '' })).toBe('their court-appointed deputy');
  expect(authorityWords({ granted_by: 'legal_representative', authority: 'lasting_power_of_attorney', authority_reference: 'LPA-1' })).toBe('their attorney under a Lasting Power of Attorney (reference LPA-1)');
});
