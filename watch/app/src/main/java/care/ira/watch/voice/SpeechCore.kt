package care.ira.watch.voice

import kotlin.coroutines.resume
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

/*
 * The rules for listening and speaking, with no Android in them, so they are tested on the JVM.
 * The Android adapters (AndroidListener, AndroidSpeaker) only translate to and from the platform.
 *
 * Listening:
 *   - every recogniser call happens on `main` (Android requires its main thread);
 *   - one recogniser at a time, created for one answer and destroyed after it, always, also on
 *     timeout and cancellation;
 *   - a result that arrives after the answer was given up on is ignored;
 *   - no recogniser on this watch: null at once ("not heard"), never a crash;
 *   - no microphone permission: no recogniser is created, and the reason comes back;
 *   - "language unavailable / not supported", "no match" or an empty transcript: one retry without
 *     prefer-offline, inside the same time limit; for Talk only, the system's speak-now screen last.
 *
 * Speaking:
 *   - waits for the engine to be ready, for at most READY_TIMEOUT_MS, then gives up silently;
 *   - one utterance at a time, each with its own id, so a finished sentence never releases the
 *     wrong waiter;
 *   - every utterance has a time limit from its length, so a stuck engine cannot hold up the
 *     caller (and the caller may be on the way to sending help);
 *   - "louder" raises the volume for that utterance only and puts it back afterwards.
 */

/** One platform speech recogniser, used for a single answer. */
interface Recognizer {
    /** `preferOffline` asks for the on-watch model; the retry asks without it (Task 3a). */
    fun start(preferOffline: Boolean, onResult: (String?) -> Unit, onError: (Int) -> Unit)
    fun cancel()
    fun destroy()
}

interface RecognizerFactory {
    fun available(): Boolean
    fun create(): Recognizer
    /** Whether the wearer has allowed the microphone. Without it no recogniser is created at all. */
    fun microphoneAllowed(): Boolean = true
    /** One line for the listening log (never the words heard). */
    fun log(line: String) {}
}

/**
 * The system's own "speak now" screen (RecognizerIntent.ACTION_RECOGNIZE_SPEECH), used for Talk only when the
 * watch's recogniser cannot be used at all. Null from [recognise] means nothing came back.
 */
interface SpeechScreen {
    fun available(): Boolean
    suspend fun recognise(timeoutMs: Long): String?
}

/** Why nothing was heard, so the watch can say so in plain words (spoken and shown as a caption). */
enum class NotHeard { NONE, NO_MICROPHONE, NO_RECOGNISER, LANGUAGE, NETWORK, BUSY, SILENCE, FAILED }

data class Heard(val text: String?, val why: NotHeard) {
    companion object {
        fun of(text: String?) = Heard(text, NotHeard.NONE)
    }
}

/** What the platform's recogniser error codes mean here (android.speech.SpeechRecognizer.ERROR_*). */
object RecogniserErrors {
    const val NETWORK_TIMEOUT = 1
    const val NETWORK = 2
    const val AUDIO = 3
    const val SERVER = 4
    const val CLIENT = 5
    const val SPEECH_TIMEOUT = 6
    const val NO_MATCH = 7
    const val BUSY = 8
    const val INSUFFICIENT_PERMISSIONS = 9
    const val TOO_MANY_REQUESTS = 10
    const val SERVER_DISCONNECTED = 11
    const val LANGUAGE_NOT_SUPPORTED = 12
    const val LANGUAGE_UNAVAILABLE = 13

    /** Errors after which one more try, without prefer-offline, can still hear the person. */
    val RETRY_ONLINE = setOf(LANGUAGE_NOT_SUPPORTED, LANGUAGE_UNAVAILABLE, NO_MATCH)

    fun why(code: Int): NotHeard = when (code) {
        INSUFFICIENT_PERMISSIONS -> NotHeard.NO_MICROPHONE
        LANGUAGE_NOT_SUPPORTED, LANGUAGE_UNAVAILABLE -> NotHeard.LANGUAGE
        NETWORK, NETWORK_TIMEOUT, SERVER, SERVER_DISCONNECTED, TOO_MANY_REQUESTS -> NotHeard.NETWORK
        BUSY -> NotHeard.BUSY
        SPEECH_TIMEOUT, NO_MATCH -> NotHeard.SILENCE
        else -> NotHeard.FAILED
    }
}

/**
 * How long the recogniser waits for an older speaker (Task E, 9 December 2026). Android's defaults end
 * a turn after about a second of silence, which cut people off mid-sentence when they paused to think.
 * The recognisers that honour these extras (Google's, Samsung's) wait this long; one that ignores them
 * keeps its own default, and the slow-start rule below still applies.
 */
object ListeningWindow {
    /** Silence after speech before the turn is complete. */
    const val COMPLETE_SILENCE_MS = 2_500L
    /** Silence after speech before the turn is probably complete. */
    const val POSSIBLY_COMPLETE_SILENCE_MS = 2_000L
    /**
     * "No speech yet" (error 6) ends a try after about five seconds on most recognisers. Someone who
     * takes longer to start gets one more try in the same time limit, so they have about ten seconds.
     */
    const val SLOW_START_TRIES = 1
}

class RecognizerListener(
    private val factory: RecognizerFactory,
    private val main: CoroutineDispatcher,
    private val screen: SpeechScreen? = null,
) : Listener {
    private val one = Mutex()

    companion object {
        /** The pause between the first recogniser's end and the retry, inside the same time limit. */
        const val RETRY_PAUSE_MS = 500L
    }

    override suspend fun listen(timeoutMs: Long): String? = hear(timeoutMs, allowScreen = false).text

    /**
     * Listens for one answer within `timeoutMs` in all. First with prefer-offline; on "language not available",
     * "language not supported", "no match" or an empty transcript, once more without it (a fresh recogniser, created
     * only after the first is destroyed). With `allowScreen` (Talk only), the system's speak-now screen is the last
     * resort when the watch has no recogniser or neither try could use the language. Every step goes to the log.
     */
    override suspend fun hear(timeoutMs: Long, allowScreen: Boolean): Heard = one.withLock {
        withContext(main) {
            if (!factory.microphoneAllowed()) {
                factory.log("refused why=no_microphone")
                return@withContext Heard(null, NotHeard.NO_MICROPHONE)
            }
            var why = NotHeard.SILENCE
            val heard = withTimeoutOrNull(timeoutMs) {
                if (!factory.available()) {
                    why = NotHeard.NO_RECOGNISER
                    return@withTimeoutOrNull null
                }
                val tries = ArrayDeque(listOf(true, false))
                var slowStarts = 0
                while (tries.isNotEmpty()) {
                    val preferOffline = tries.removeFirst()
                    val (text, code) = once(preferOffline)
                    if (!text.isNullOrBlank()) return@withTimeoutOrNull text
                    why = if (code == null) NotHeard.SILENCE else RecogniserErrors.why(code)
                    if (code == RecogniserErrors.SPEECH_TIMEOUT && slowStarts < ListeningWindow.SLOW_START_TRIES) {
                        // Nothing said yet: the person may be slow to start. Listen once more, same way.
                        slowStarts++
                        factory.log("again why=no_speech_yet offline=$preferOffline")
                        delay(RETRY_PAUSE_MS)
                        tries.addFirst(preferOffline)
                        continue
                    }
                    val retry = preferOffline && (code == null || code in RecogniserErrors.RETRY_ONLINE)
                    if (!retry) break
                    factory.log("retry prefer_offline=false after=${code ?: "empty"}")
                    // A recogniser created at once after the last was destroyed was refused with error 11 (server
                    // disconnected) on the emulator (run 48260907719): the service is still letting go of the first.
                    delay(RETRY_PAUSE_MS)
                }
                null
            }
            if (heard != null) return@withContext Heard.of(heard)
            val last = screen
            if (allowScreen && why in setOf(NotHeard.NO_RECOGNISER, NotHeard.LANGUAGE) && last != null && last.available()) {
                factory.log("fallback screen why=${why.name.lowercase()}")
                val text = last.recognise(timeoutMs)?.takeIf { it.isNotBlank() }
                factory.log("fallback screen chars=${text?.length ?: 0}")
                if (text != null) return@withContext Heard.of(text)
            }
            factory.log("not_heard why=${why.name.lowercase()}")
            Heard(null, why)
        }
    }

    /** One recogniser, one answer: the text, or null and the error code (null code: an empty transcript). */
    private suspend fun once(preferOffline: Boolean): Pair<String?, Int?> {
        val rec = factory.create()
        try {
            return suspendCancellableCoroutine { cont ->
                rec.start(
                    preferOffline = preferOffline,
                    onResult = { text -> if (cont.isActive) cont.resume(text?.takeIf { it.isNotBlank() } to null) },
                    onError = { code -> if (cont.isActive) cont.resume(null to code) },
                )
            }
        } finally {
            rec.cancel()
            rec.destroy()
        }
    }
}

/** One platform text-to-speech engine. `speak` returns false when the engine refused at once. */
interface SpeechEngine {
    /** Starts the engine; `onReady(true)` once it can speak, `onReady(false)` if it never will. */
    fun init(onReady: (Boolean) -> Unit)
    fun setRate(rate: Float)
    fun speak(text: String, id: String, volume: Float, onDone: (String) -> Unit): Boolean
    /** `ownVoice`: a help or fall line, always said by the watch's own voice (IraVoice, D-141). */
    fun speak(text: String, id: String, volume: Float, onDone: (String) -> Unit, ownVoice: Boolean): Boolean =
        speak(text, id, volume, onDone)
    fun stop()
    fun shutdown()
}

/** The stream volume, so "louder" can be undone. */
interface VolumeControl {
    fun current(): Int
    fun max(): Int
    fun set(level: Int)
}

class EngineSpeaker(
    private val engine: SpeechEngine,
    private val volume: VolumeControl?,
    private val main: CoroutineDispatcher,
    private val newId: () -> String = { java.util.UUID.randomUUID().toString() },
) : Speaker {
    private val one = Mutex()
    private var state = 0 // 0 not started, 1 starting, 2 ready, 3 failed
    private val readyWaiters = mutableListOf<(Boolean) -> Unit>()
    private var rate = 0.9f
    /** Ordinary lines play at this (R30, D-161); louder lines, help and falls, always at 1.0. */
    private var ordinaryVolume = ORDINARY_VOLUME

    companion object {
        /** The volume ordinary lines shipped with, and the range the profile may set (care/personal.py VOLUME_RANGE). */
        const val ORDINARY_VOLUME = 0.8f
        const val MIN_VOLUME = 0.5f
        const val MAX_VOLUME = 1.0f
        const val READY_TIMEOUT_MS = 4_000L
        /** A sentence may take this long plus PER_CHAR_MS per character, and never more than MAX_UTTERANCE_MS. */
        const val BASE_UTTERANCE_MS = 3_000L
        const val PER_CHAR_MS = 90L
        const val MAX_UTTERANCE_MS = 30_000L
        fun limitFor(text: String): Long = (BASE_UTTERANCE_MS + PER_CHAR_MS * text.length).coerceAtMost(MAX_UTTERANCE_MS)
    }

    override fun setRate(rate: Float) {
        this.rate = rate.coerceIn(0.6f, 1.2f)
        if (state == 2) engine.setRate(this.rate)
    }

    override fun setVolume(volume: Float) {
        ordinaryVolume = if (volume.isNaN()) ORDINARY_VOLUME else volume.coerceIn(MIN_VOLUME, MAX_VOLUME)
    }

    private suspend fun ready(): Boolean = withContext(main) {
        when (state) {
            2 -> true
            3 -> false
            else -> withTimeoutOrNull(READY_TIMEOUT_MS) {
                suspendCancellableCoroutine<Boolean> { cont ->
                    readyWaiters += { ok -> if (cont.isActive) cont.resume(ok) }
                    if (state == 0) {
                        state = 1
                        engine.init { ok ->
                            state = if (ok) 2 else 3
                            if (ok) engine.setRate(rate)
                            val waiting = readyWaiters.toList()
                            readyWaiters.clear()
                            waiting.forEach { it(ok) }
                        }
                    }
                }
            } ?: false
        }
    }

    override suspend fun speak(text: String, louder: Boolean) {
        if (text.isBlank()) return
        one.withLock {
            if (!ready()) return@withLock
            withContext(main) {
                val before = if (louder) volume?.current() else null
                try {
                    if (louder) volume?.let { it.set(it.max()) }
                    val id = newId()
                    withTimeoutOrNull(limitFor(text)) {
                        suspendCancellableCoroutine<Unit> { cont ->
                            // Louder lines are help and fall lines: the watch's own voice says them (D-141).
                            val accepted = engine.speak(text, id, if (louder) MAX_VOLUME else ordinaryVolume, { finished ->
                                if (finished == id && cont.isActive) cont.resume(Unit)
                            }, ownVoice = louder)
                            if (!accepted && cont.isActive) cont.resume(Unit)
                        }
                    } ?: engine.stop() // over time: stop it, never wait on a stuck engine
                } finally {
                    if (before != null) volume?.set(before)
                }
            }
        }
    }

    override fun shutdown() {
        engine.shutdown()
        state = 0
    }
}
