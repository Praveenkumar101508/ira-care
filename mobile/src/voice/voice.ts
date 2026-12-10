/**
 * Voice in and out on the phone (remediation C2).
 *
 * Out: IRA's answer is read aloud as each sentence arrives (expo-speech, the platform's own
 * text-to-speech). In: the person taps Speak and says what they want; the phone's own speech
 * recogniser turns it into text (expo-speech-recognition 1.1.1, the Expo SDK 52 line), which is
 * then sent exactly as if typed.
 *
 * Both native modules are loaded behind a guard, so the web build, the tests and an older
 * install keep working: `listen` is then simply unavailable and the screen keeps typing only.
 * IRA keeps no recording: recognition runs one utterance at a time and only the text is sent,
 * the same as typing. The phone's own recogniser (Apple's or Google's) may process the audio on
 * its maker's servers under that maker's terms; the permission prompt says the phone does the
 * listening, and the DPIA must cover it before real use.
 */

export interface Speaker { speak(text: string, options?: { language?: string; rate?: number }): void; stop(): void }

export type Heard = { text: string } | { error: 'not_allowed' | 'nothing_heard' | 'unavailable' | 'busy' | 'failed' };

export interface Listener {
  available(): boolean;
  /** One utterance: resolves with the final text, or why there is none. Never throws. */
  listen(language: string): Promise<Heard>;
  stop(): void;
}

type SpeechModule = { speak(text: string, opts?: Record<string, unknown>): void; stop(): void };
type Subscription = { remove(): void };
type RecognitionModule = {
  isRecognitionAvailable(): boolean;
  requestPermissionsAsync(): Promise<{ granted: boolean }>;
  start(options: Record<string, unknown>): void;
  stop(): void;
  abort(): void;
  addListener(event: string, fn: (e: any) => void): Subscription; // eslint-disable-line @typescript-eslint/no-explicit-any
};

function load<T>(name: 'expo-speech' | 'expo-speech-recognition'): T | null {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mod = name === 'expo-speech' ? require('expo-speech') : require('expo-speech-recognition').ExpoSpeechRecognitionModule;
    return (mod ?? null) as T | null;
  } catch {
    return null;
  }
}

/** The phone's text-to-speech; a silent stand-in where it is missing. */
export function makeSpeaker(mod: SpeechModule | null = load<SpeechModule>('expo-speech')): Speaker {
  return {
    speak(text, options) {
      if (!mod || !text.trim()) return;
      try { mod.speak(text, { language: options?.language ?? 'en-GB', rate: options?.rate ?? 0.9 }); } catch { /* speech is a help, never a failure */ }
    },
    stop() { try { mod?.stop(); } catch { /* ignore */ } },
  };
}

/**
 * Recogniser errors that mean the previous session has not been let go yet (Android 15 releases the
 * recognition service a moment after it ends: phone emulator, Android 15, PR #275). One more try after
 * a short pause hears the person; a second refusal is told as "busy", in plain words.
 */
const RETRY_ERRORS = new Set(['busy', 'client', 'recognizer-busy']);
export const RETRY_PAUSE_MS = 700;

/** The phone's speech recogniser, one utterance at a time. */
export function makeListener(mod: RecognitionModule | null = load<RecognitionModule>('expo-speech-recognition'), timeoutMs = 20_000,
  pause: (ms: number) => Promise<void> = (ms) => new Promise((r) => setTimeout(r, ms))): Listener {
  const available = () => { try { return !!mod && mod.isRecognitionAvailable(); } catch { return false; } };
  /** One try. `retry` is set when the recogniser said it is still busy with the last one. */
  const once = (m: RecognitionModule, language: string) => new Promise<{ heard: Heard; retry: boolean }>((resolve) => {
    let text = '';
    let settled = false;
    const subs: Subscription[] = [];
    const done = (h: Heard, retry = false) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      subs.forEach((s) => { try { s.remove(); } catch { /* ignore */ } });
      resolve({ heard: h, retry });
    };
    // A recogniser that never ends must not leave the screen listening for ever.
    const timer = setTimeout(() => { try { m.abort(); } catch { /* ignore */ } done(text.trim() ? { text: text.trim() } : { error: 'nothing_heard' }); }, timeoutMs);
    subs.push(m.addListener('result', (e: { isFinal?: boolean; results?: { transcript?: string }[] }) => {
      const t = e?.results?.[0]?.transcript ?? '';
      if (t) text = t;
      if (e?.isFinal && text.trim()) done({ text: text.trim() });
    }));
    subs.push(m.addListener('error', (e: { error?: string; message?: string }) => {
      const code = e?.error ?? '';
      if (code === 'no-speech' || code === 'speech-timeout') return done({ error: 'nothing_heard' });
      if (code === 'not-allowed') return done({ error: 'not_allowed' });
      // Named in the log, so a failure on a device or in CI says which error it was. Never the words heard.
      console.warn(`IRA listening error: ${code || 'unknown'}`);
      if (RETRY_ERRORS.has(code)) return done({ error: 'busy' }, true);
      return done({ error: 'failed' });
    }));
    subs.push(m.addListener('end', () => done(text.trim() ? { text: text.trim() } : { error: 'nothing_heard' })));
    try {
      m.start({ lang: language, interimResults: true, continuous: false, maxAlternatives: 1 });
    } catch (err) {
      console.warn(`IRA listening could not start: ${err instanceof Error ? err.message : 'unknown'}`);
      done({ error: 'busy' }, true);
    }
  });
  return {
    available,
    stop() { try { mod?.stop(); } catch { /* ignore */ } },
    async listen(language) {
      if (!mod || !available()) return { error: 'unavailable' };
      try {
        const perm = await mod.requestPermissionsAsync();
        if (!perm.granted) return { error: 'not_allowed' };
      } catch { return { error: 'not_allowed' }; }
      const first = await once(mod, language);
      if (!first.retry) return first.heard;
      try { mod.abort(); } catch { /* ignore */ }
      await pause(RETRY_PAUSE_MS);
      return (await once(mod, language)).heard;
    },
  };
}

/** Plain words for the person when nothing usable was heard. */
export function heardWords(h: Heard): string | null {
  if ('text' in h) return null;
  return {
    not_allowed: 'The phone has not been allowed to use the microphone. You can type instead, or allow it in Settings.',
    nothing_heard: "I didn't catch that. Please tap Speak and try again, or type.",
    unavailable: 'Speaking is not available on this phone. Please type instead.',
    busy: 'The microphone is busy. Please tap Speak again in a moment, or type.',
    failed: "Something went wrong while listening. Please try again, or type.",
  }[h.error];
}
