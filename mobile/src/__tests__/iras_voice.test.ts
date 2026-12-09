import { CareClient } from '../api/client';
import { base64, makeIraSpeaker, makeWavPlayer, speedFor, type VoiceSource, type WavPlayer } from '../voice/iraVoice';
import type { Speaker } from '../voice/voice';

/** IRA's own voice on the phone (D-141): the server's voice, in order, with the phone's voice as the fallback. */

const wav = (n = 100) => new Uint8Array(n).buffer;
const flush = async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); };

function fakes(source: VoiceSource) {
  const events: string[] = [];
  const pending: ((ok: boolean) => void)[] = [];
  const player: WavPlayer = {
    play: (w) => { events.push(`play:${w.byteLength}`); return new Promise((r) => pending.push(r)); },
    stop: () => { events.push('player-stop'); pending.splice(0).forEach((r) => r(false)); },
  };
  const phone: Speaker = { speak: (t) => events.push(`phone:${t}`), stop: () => events.push('phone-stop') };
  const logs: string[] = [];
  return { events, pending, speaker: makeIraSpeaker(source, player, phone, (l) => logs.push(l)), logs };
}

test('lines are asked for at once and played one after another, in order', async () => {
  const asked: string[] = [];
  const f = fakes(async (t) => { asked.push(t); return wav(t.length + 100); });
  f.speaker.speak('Good morning.');
  f.speaker.speak('The carer comes at ten.');
  expect(asked).toEqual(['Good morning.', 'The carer comes at ten.']);
  await flush();
  expect(f.events).toEqual(['play:113']);
  f.pending.shift()!(true);
  await flush();
  expect(f.events).toEqual(['play:113', 'play:123']);
  expect(f.logs[0]).toMatch(/^voice source=server first_sound_ms=\d+$/);
});

test('no server voice: the phone reads that line and the rest of the reply, never two voices at once', async () => {
  let n = 0;
  const f = fakes(async () => (n++ === 0 ? null : wav()));
  f.speaker.speak('One.');
  f.speaker.speak('Two.');
  await flush();
  expect(f.events).toEqual(['phone:One.', 'phone:Two.']);
  expect(f.logs).toEqual(['voice source=phone why=no_server_voice', 'voice source=phone why=reply_on_phone']);
});

test('audio the phone cannot play falls back to the phone voice for that line', async () => {
  const f = fakes(async () => wav());
  f.speaker.speak('Hello.');
  await flush();
  f.pending.shift()!(false);
  await flush();
  expect(f.events).toEqual(['play:100', 'phone:Hello.']);
});

test('a source that throws is the same as no voice', async () => {
  const f = fakes(async () => { throw new Error('offline'); });
  f.speaker.speak('Hello.');
  await flush();
  expect(f.events).toEqual(['phone:Hello.']);
});

test('stop silences both voices and drops lines not yet played; the next reply tries the server again', async () => {
  let n = 0;
  const f = fakes(async () => (n++ === 0 ? null : wav()));
  f.speaker.speak('One.');
  await flush();
  f.speaker.stop();
  f.speaker.speak('Two.');
  f.speaker.speak('Three.');
  await flush();
  f.speaker.stop();
  await flush();
  expect(f.events).toEqual(['phone:One.', 'player-stop', 'phone-stop', 'play:100', 'player-stop', 'phone-stop']);
});

test('empty lines are not spoken; the speed follows the phone rate within the server limits', async () => {
  const speeds: number[] = [];
  const f = fakes(async (_t, s) => { speeds.push(s); return null; });
  f.speaker.speak('   ');
  f.speaker.speak('Hi.', { rate: 0.9 });
  f.speaker.speak('Hi.', { rate: 2 });
  await flush();
  expect(speeds).toEqual([1, 1.3]);
  expect(speedFor(0.45)).toBe(0.7);
  expect(speedFor()).toBe(1);
});

test('base64 matches the standard encoding', () => {
  for (const s of ['', 'a', 'ab', 'abc', 'RIFF$\u0000WAVEfmt ']) {
    expect(base64(new Uint8Array([...s].map((c) => c.charCodeAt(0))))).toBe(Buffer.from(s, 'latin1').toString('base64'));
  }
});

test('the expo-av player plays a data URI, reports the end, and is missing without the module', async () => {
  expect(makeWavPlayer(null)).toBeNull();
  let status: ((s: { isLoaded: boolean; didJustFinish?: boolean }) => void) | null = null;
  const calls: string[] = [];
  const sound = {
    setOnPlaybackStatusUpdate: (fn: typeof status) => { status = fn; },
    stopAsync: async () => { calls.push('stop'); },
    unloadAsync: async () => { calls.push('unload'); },
  };
  const player = makeWavPlayer({ Audio: { Sound: { createAsync: async (src: { uri: string }) => { calls.push(src.uri.slice(0, 22)); return { sound }; } } } })!;
  const done = player.play(new Uint8Array([82, 73, 70, 70]).buffer);
  await flush();
  status!({ isLoaded: true, didJustFinish: true });
  await expect(done).resolves.toBe(true);
  await flush();
  expect(calls).toEqual(['data:audio/wav;base64,', 'stop', 'unload']);
  const stopped = player.play(wav());
  await flush();
  player.stop();
  await expect(stopped).resolves.toBe(false);
});

function speechFetch(status: number, type: string) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const f = (async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    return { ok: status === 200, status, headers: { get: () => type }, arrayBuffer: async () => wav(64), json: async () => ({}) } as unknown as Response;
  }) as unknown as typeof fetch;
  return { f, calls };
}

test('the client asks the care server for the line in IRA\'s voice, and gives null rather than an error', async () => {
  const session = { baseUrl: 'http://care.invalid', accessToken: 'tok', workspaceId: 'ws-1' };
  const ok = speechFetch(200, 'audio/wav');
  const out = await new CareClient(session, ok.f).speech('Good morning.', 1.1);
  expect(out?.byteLength).toBe(64);
  expect(ok.calls[0].url).toBe('http://care.invalid/api/v1/care/speech');
  expect(JSON.parse(String(ok.calls[0].init?.body))).toEqual({ text: 'Good morning.', speed: 1.1 });
  expect((ok.calls[0].init?.headers as Record<string, string>)['X-Workspace-ID']).toBe('ws-1');
  expect(await new CareClient(session, speechFetch(503, 'application/json').f).speech('Hi.')).toBeNull();
  expect(await new CareClient(session, speechFetch(200, 'text/html').f).speech('Hi.')).toBeNull();
  const never = (() => new Promise(() => {})) as unknown as typeof fetch;
  expect(await new CareClient(session, never).speech('Hi.', 1, 10)).toBeNull();
  const none = speechFetch(200, 'audio/wav');
  expect(await new CareClient(session, none.f).speech('x'.repeat(401))).toBeNull();
  expect(none.calls).toHaveLength(0);
});
