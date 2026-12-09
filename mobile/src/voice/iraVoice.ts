/**
 * IRA's own voice on the phone (D-141): the same voice the watch uses, made by the care server
 * (POST /care/speech, the Kokoro voice) and played here. Each line is asked for as soon as it
 * arrives, so the next one is ready while this one plays, and lines are played strictly in order.
 *
 * The phone's own voice (expo-speech) is the fallback, never a failure: no server voice, no answer
 * in time, or audio this phone cannot play, and that line and the rest of the reply are read by the
 * phone instead, so two voices never talk over each other. Stop (leaving the screen, a new message,
 * Read aloud off) silences both at once.
 */
import type { Speaker } from './voice';

/** Asks the server for one line in IRA's voice: a WAV file, or null. Never throws. */
export type VoiceSource = (text: string, speed: number) => Promise<ArrayBuffer | null>;

/** Plays one WAV file. Resolves true when it played to the end, false when it could not. */
export interface WavPlayer { play(wav: ArrayBuffer): Promise<boolean>; stop(): void }

/** The phone's speech rate (0.9 is the app's normal) as the server voice's speed (1 is normal). */
export function speedFor(rate = 0.9): number {
  return Math.min(1.3, Math.max(0.7, Math.round((rate / 0.9) * 100) / 100));
}

export function makeIraSpeaker(source: VoiceSource, player: WavPlayer, fallback: Speaker,
                               log: (line: string) => void = () => {}): Speaker {
  let generation = 0;
  let onPhone = false;
  let chain: Promise<void> = Promise.resolve();
  return {
    speak(text, options) {
      if (!text.trim()) return;
      const mine = generation;
      const started = Date.now();
      const audio = onPhone ? Promise.resolve(null) : source(text, speedFor(options?.rate)).catch(() => null);
      chain = chain.then(async () => {
        if (mine !== generation) return;
        const wav = onPhone ? null : await audio;
        if (mine !== generation) return;
        if (wav && wav.byteLength > 44) {
          log(`voice source=server first_sound_ms=${Date.now() - started}`);
          if (await player.play(wav)) return;
          if (mine !== generation) return;
        }
        log(`voice source=phone why=${onPhone ? 'reply_on_phone' : wav ? 'not_playable' : 'no_server_voice'}`);
        onPhone = true;
        fallback.speak(text, options);
      });
    },
    stop() {
      generation += 1;
      onPhone = false;
      chain = Promise.resolve();
      player.stop();
      fallback.stop();
    },
  };
}

const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';

/** Base64 without relying on btoa or Buffer, which not every JavaScript engine the app runs on has. */
export function base64(bytes: Uint8Array): string {
  let out = '';
  for (let i = 0; i < bytes.length; i += 3) {
    const a = bytes[i], b = bytes[i + 1], c = bytes[i + 2];
    const n = (a << 16) | ((b ?? 0) << 8) | (c ?? 0);
    out += B64[(n >> 18) & 63] + B64[(n >> 12) & 63] + (b === undefined ? '=' : B64[(n >> 6) & 63]) + (c === undefined ? '=' : B64[n & 63]);
  }
  return out;
}

/** Seconds of sound in a 16-bit mono WAV of this many bytes at the server's 24 kHz. */
const secondsIn = (bytes: number) => Math.max(0, bytes - 44) / 48_000;

type Status = { isLoaded: boolean; didJustFinish?: boolean; error?: string };
type Sound = { setOnPlaybackStatusUpdate(fn: (s: Status) => void): void; stopAsync(): Promise<unknown>; unloadAsync(): Promise<unknown> };
type AvModule = { Audio: { Sound: { createAsync(source: { uri: string }, initial: { shouldPlay: boolean }): Promise<{ sound: Sound }> } } };

function loadAv(): AvModule | null {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mod = require('expo-av') as AvModule;
    return mod?.Audio?.Sound ? mod : null;
  } catch {
    return null;
  }
}

/** Plays WAV files with expo-av; null where it is missing (the web build, the tests, an older install). */
export function makeWavPlayer(mod: AvModule | null = loadAv()): WavPlayer | null {
  if (!mod) return null;
  let current: { sound: Sound | null; finish: (ok: boolean) => void } | null = null;
  return {
    play(wav) {
      return new Promise<boolean>((resolve) => {
        let settled = false;
        const me = { sound: null as Sound | null, finish: (ok: boolean) => {} };
        // A sound that never reports its end must not hold the next line for ever.
        const timer = setTimeout(() => me.finish(false), (secondsIn(wav.byteLength) + 3) * 1000);
        me.finish = (ok: boolean) => {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          if (current === me) current = null;
          const s = me.sound;
          if (s) void s.stopAsync().catch(() => {}).then(() => s.unloadAsync()).catch(() => {});
          resolve(ok);
        };
        current?.finish(false);
        current = me;
        mod.Audio.Sound.createAsync({ uri: `data:audio/wav;base64,${base64(new Uint8Array(wav))}` }, { shouldPlay: true })
          .then(({ sound }) => {
            me.sound = sound;
            if (settled) { void sound.unloadAsync().catch(() => {}); return; }
            sound.setOnPlaybackStatusUpdate((s) => {
              if (s.didJustFinish) me.finish(true);
              else if (!s.isLoaded && s.error) me.finish(false);
            });
          })
          .catch(() => me.finish(false));
      });
    },
    stop() { current?.finish(false); },
  };
}
