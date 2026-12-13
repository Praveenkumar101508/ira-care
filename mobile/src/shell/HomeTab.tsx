import React from 'react';
import { Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { Text } from '../appearance/Text';
import type { Alert, Device, Person, Reminder, Visit } from '../api/types';
import { orderCards } from '../appearance/theme';
import { alertTitle, needsSomeone, sortAlerts } from '../model/alerts';
import { HOME_CARDS, nextVisit, nextVisitWords, openReminders, todaysVisits, type Experience, type Membership } from '../model/experience';
import { deviceSummary, timeAgo } from '../model/format';
import { REMINDER_WORDS, reminderTitle } from '../model/reminders';
import { visitTitle } from '../model/visits';
import { calmLine, type LastCheckin } from '../model/calm';
import { NOT_A_PHONE } from '../pushWords';
import { BigButton, Body, Card, Muted, Screen, useColors } from '../ui';

/** Shown in place of "No open alerts." while the server cannot be reached (G2.i). */
export const STALE_WORDS = 'Cannot reach the care server. Alerts may be out of date.';

export interface HomeData {
  experience: Experience; memberships: Membership[]; people: Person[]; person?: Person; device?: Device;
  alerts: Alert[]; visits: Visit[]; reminders: Reminder[]; lastCheckin?: LastCheckin | null;
  cardOrder: string[]; error: string;
  /** Whether this phone is registered for alerts (null while checking) and, when not, why in words
   *  (`mobile/src/push.ts`): a family member or carer whose phone blocks notifications is told on the
   *  home screen, not only in Settings (safety audit R27, D-156). */
  pushRegistered?: boolean | null; pushReason?: string | null;
}

export interface HomeActions {
  onHelp: () => void; onTalk: () => void; onHealth?: () => void; onAlerts: () => void; onCare: () => void; onSettings: () => void;
  onSwitchPerson: (p: Person) => void; onOnMyWay: (a: Alert) => void; onArrive: (v: Visit) => void; onDepart: (v: Visit) => void;
  onReminder: (r: Reminder, action: 'confirm' | 'snooze' | 'skip') => void;
  /** Ask IRA to check in on the selected person now; absent when nobody is selected. */
  onCheckInNow?: () => void;
}

/**
 * The home screen of the one app, by experience. The wearer sees their day;
 * family see the person; a carer sees today's visits. The person's own card
 * order applies, but Help (wearer) and the alerts that need someone (family,
 * carer) are drawn first whatever the order, in the fixed urgent colour.
 */
export const PUSH_OFF_WORDS = 'This phone is not registered for alerts, so alerts cannot reach it. Open Settings and press Register this phone.';

export function HomeTab({ d, a }: { d: HomeData; a: HomeActions }) {
  const c = useColors();
  const name = d.person ? (d.person.preferred_name || d.person.display_name) : '';
  const urgent = sortAlerts(d.alerts).filter(needsSomeone);
  const cards = orderCards(HOME_CARDS[d.experience], d.cardOrder).map((x) => x.key);
  const title = d.experience === 'wearer' ? `Hello${name ? `, ${name}` : ''}` : d.experience === 'carer' ? 'Today' : name || 'Care circle';

  // In the urgent banner, I'm on my way sits beside the tappable words, not inside them: on iOS a
  // pressable is one accessibility element, so a button inside it could not be reached by VoiceOver.
  const urgentFirst = d.experience === 'wearer' ? (
    <Card key="help-first" testID="card-help">
      <Body>If you need someone, press Help. Your family and carers are told at once, with where you are.</Body>
      <BigButton label="Help" color={c.sos} testID="home-help" hint="Tells your family and carers you need them now" onPress={a.onHelp} />
    </Card>
  ) : urgent.length > 0 ? (
    <View key="alerts-first" testID="urgent-banner" style={[styles.banner, { backgroundColor: c.sos }]}>
      <Pressable onPress={a.onAlerts} testID="urgent-banner-open" accessibilityRole="button">
        <Text style={styles.bannerText} maxFontSizeMultiplier={2}>{urgent.length === 1 ? '1 alert needs someone' : `${urgent.length} alerts need someone`}. Tap to see.</Text>
        {urgent[0] ? <Text style={styles.bannerDetail} maxFontSizeMultiplier={2}>{alertTitle(urgent[0])}{urgent[0].opened_at ? ` · ${timeAgo(urgent[0].opened_at)}` : ''}</Text> : null}
      </Pressable>
      {urgent[0] && d.experience === 'family' ? (
        <BigButton label="I'm on my way" color="#FFFFFF" textColor={c.sos} testID="home-on-my-way" hint="Tells everyone you are going" onPress={() => a.onOnMyWay(urgent[0])} />
      ) : null}
    </View>
  ) : d.error ? (
    // The last refresh failed: what is on screen may be out of date, so it is not called well.
    <Card key="alerts-first" testID="card-stale"><Text style={{ color: c.urgent, fontSize: 16 }} maxFontSizeMultiplier={2}>{STALE_WORDS}</Text></Card>
  ) : (
    // The calm home (docs/design/UI.md): one true line first, then what a family member or carer does.
    // Talk to IRA is not here: it is the wearer's own (their 'talk' card), never offered to family or carers.
    <Card key="alerts-first" testID="card-alerts">
      <Text style={[styles.calm, { color: c.ok }]} maxFontSizeMultiplier={2} accessibilityRole="header" testID="calm-line">{calmLine(d.alerts, d.lastCheckin, d.person?.timezone)}</Text>
      <Muted>No open alerts.</Muted>
      {d.person && a.onCheckInNow ? <BigButton label="Check in now" color={c.ok} testID="home-check-in" hint={`Asks IRA to check in on ${name} now`} onPress={a.onCheckInNow} /> : null}
      <BigButton label="Alerts" color={c.muted} testID="home-alerts" hint="Every alert, open and resolved" onPress={a.onAlerts} />
    </Card>
  );

  // Alerts cannot reach this phone: said where the person looks first, with the words from push.ts and
  // the way to Settings. Not for the wearer (the watch is theirs, alerts go to others) and not on an
  // emulator, which is no phone and is already told so in Settings.
  const pushOff = d.experience !== 'wearer' && d.pushRegistered === false && d.pushReason !== NOT_A_PHONE ? (
    <Card key="push-off" testID="card-push-off">
      <Text style={[styles.h, { color: c.urgent }]} maxFontSizeMultiplier={2} accessibilityRole="header">Alerts cannot reach this phone</Text>
      <Body>{d.pushReason || PUSH_OFF_WORDS}</Body>
      <BigButton label="Open Settings" color={c.urgent} testID="home-push-settings" hint="Where this phone is registered for alerts" onPress={a.onSettings} />
    </Card>
  ) : null;

  const render = (key: string): React.ReactNode => {
    switch (key) {
      case 'help': case 'alerts': return null; // drawn first, above
      case 'next_visit': { const v = nextVisit(d.visits); return (
        <Card key={key} testID="card-next-visit"><Text style={[styles.h, { color: c.text }]}>Next visit</Text><Body>{nextVisitWords(v)}</Body>
          {v?.purpose ? <Muted>{v.purpose}</Muted> : null}</Card>); }
      case 'reminders': { const open = openReminders(d.reminders).slice(0, 4); return (
        <Card key={key} testID="card-reminders"><Text style={[styles.h, { color: c.text }]}>Reminders</Text>
          {open.length === 0 ? <Muted>Nothing waiting. Say “remind me to…” to IRA.</Muted> : open.map((r) => (
            <View key={r.id} style={styles.row}>
              <Body style={{ flex: 1 }}>{reminderTitle(r)} · {REMINDER_WORDS[r.status]}</Body>
              <Pressable onPress={() => a.onReminder(r, 'confirm')} accessibilityRole="button" accessibilityLabel={`Done: ${r.text}`} style={[styles.small, { borderColor: c.border }]}><Text style={{ color: c.ok }}>Done</Text></Pressable>
              <Pressable onPress={() => a.onReminder(r, 'snooze')} accessibilityRole="button" accessibilityLabel={`Later: ${r.text}`} style={[styles.small, { borderColor: c.border }]}><Text style={{ color: c.notice }}>Later</Text></Pressable>
            </View>))}</Card>); }
      case 'health': return a.onHealth ? (<Card key={key} testID="card-health"><Text style={[styles.h, { color: c.text }]}>My health</Text>
        <Body>Your steps, heart rate, sleep and blood oxygen from Health Connect, and what your family can see.</Body>
        <BigButton label="My health" color={c.notice} testID="home-health" onPress={a.onHealth} /></Card>) : null;
      case 'talk': return (<Card key={key} testID="card-talk"><Text style={[styles.h, { color: c.text }]}>Talk to IRA</Text><Body>Say anything: company, a reminder, what is on today.</Body>
        <BigButton label="Talk to IRA" color={c.notice} testID="home-talk" onPress={a.onTalk} /></Card>);
      case 'sharing': return (<Card key={key} testID="card-sharing"><Text style={[styles.h, { color: c.text }]}>Who sees what</Text>
        <Body>Family see alerts and summaries. Your own words are shown only with your recorded consent. You can change what IRA remembers.</Body>
        <BigButton label="Sharing and privacy" color={c.muted} testID="home-sharing" onPress={a.onSettings} /></Card>);
      case 'person': return (<Card key={key} testID="card-person"><Text style={[styles.h, { color: c.text }]}>{name || 'The person'}</Text>
        {d.lastCheckin ? <Body>Last check-in: {d.lastCheckin.status} · {timeAgo(d.lastCheckin.scheduled_at)}{d.lastCheckin.answer_summary ? ` · ${d.lastCheckin.answer_summary}` : ''}</Body> : <Muted>No check-in yet.</Muted>}
        {d.people.length > 1 ? (<View style={styles.rowWrap}>{d.people.map((p) => (
          <Pressable key={p.id} testID={`switch-${p.id}`} accessibilityRole="button" accessibilityLabel={`Switch to ${p.preferred_name || p.display_name}`} accessibilityState={{ selected: p.id === d.person?.id }}
            onPress={() => a.onSwitchPerson(p)} style={[styles.chip, { borderColor: c.border, backgroundColor: p.id === d.person?.id ? c.notice : c.card }]}>
            <Text style={{ color: p.id === d.person?.id ? '#fff' : c.text }}>{p.preferred_name || p.display_name}</Text></Pressable>))}</View>) : null}
        <BigButton label="Open the care record" color={c.notice} testID="home-care" onPress={a.onCare} /></Card>);
      case 'updates': { const recent = sortAlerts(d.alerts).filter((x) => x.status === 'resolved').slice(0, 3); return (
        <Card key={key} testID="card-updates"><Text style={[styles.h, { color: c.text }]}>Updates</Text>
          {recent.length === 0 ? <Muted>Nothing new.</Muted> : recent.map((x) => <Body key={x.id}>{alertTitle(x)} · resolved {timeAgo(x.resolved_at)}</Body>)}</Card>); }
      case 'watch': return (<Card key={key} testID="card-watch"><Text style={[styles.h, { color: c.text }]}>The watch</Text><Body>{deviceSummary(d.device)}</Body>
        <Muted>Last sync {timeAgo(d.device?.last_sync_at)}</Muted></Card>);
      case 'visits': { const today = todaysVisits(d.visits); return (
        <Card key={key} testID="card-visits"><Text style={[styles.h, { color: c.text }]}>Today's visits</Text>
          {today.length === 0 ? <Muted>No visits planned today.</Muted> : today.map((v) => (
            <View key={v.id} style={{ marginBottom: 8 }}>
              <Body>{(d.people.find((p) => p.id === v.person_id)?.preferred_name) || ''} · {visitTitle(v)}</Body>
              {v.status === 'planned' || v.status === 'late' || v.status === 'missed' ? <BigButton label="I've arrived" testID={`arrive-${v.id}`} onPress={() => a.onArrive(v)} /> : null}
              {v.status === 'arrived' ? <BigButton label="Leaving: record the visit" color={c.notice} testID={`depart-${v.id}`} onPress={() => a.onDepart(v)} /> : null}
            </View>))}</Card>); }
      case 'people': return (<Card key={key} testID="card-people"><Text style={[styles.h, { color: c.text }]}>People</Text>
        <View style={styles.rowWrap}>{d.people.map((p) => (
          <Pressable key={p.id} testID={`switch-${p.id}`} accessibilityRole="button" accessibilityLabel={`Open ${p.preferred_name || p.display_name}`} onPress={() => { a.onSwitchPerson(p); a.onCare(); }}
            style={[styles.chip, { borderColor: c.border, backgroundColor: c.card }]}><Text style={{ color: c.text }}>{p.preferred_name || p.display_name}</Text></Pressable>))}</View></Card>);
      case 'handover': { const last = d.visits.filter((v) => v.status === 'departed' && v.handover).sort((x, y) => (y.departed_at || '').localeCompare(x.departed_at || ''))[0]; return (
        <Card key={key} testID="card-handover"><Text style={[styles.h, { color: c.text }]}>Handover</Text>
          {last ? <Body>{last.carer_name || 'A carer'}, {timeAgo(last.departed_at)}: {last.handover}</Body> : <Muted>No handover written yet.</Muted>}</Card>); }
      default: return null;
    }
  };

  return (
    <Screen title={title}>
      <ScrollView contentContainerStyle={{ paddingBottom: 24 }}>
        {urgentFirst}
        {pushOff}
        {d.error ? <Text style={{ color: c.sos }}>{d.error}</Text> : null}
        {cards.map(render)}
      </ScrollView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  banner: { borderRadius: 14, padding: 16, marginBottom: 10 },
  bannerText: { color: '#fff', fontSize: 18, fontWeight: '700' },
  bannerDetail: { color: '#fff', fontSize: 16, marginTop: 4 },
  calm: { fontSize: 22, fontWeight: '600', marginBottom: 4 },
  h: { fontSize: 18, fontWeight: '600', marginBottom: 6 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6 },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginVertical: 8 },
  small: { borderWidth: 1, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 8, minHeight: 40, justifyContent: 'center' },
  chip: { borderWidth: 1, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 8, minHeight: 40, justifyContent: 'center' },
});
