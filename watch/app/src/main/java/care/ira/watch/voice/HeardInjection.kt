package care.ira.watch.voice

import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow

/**
 * Words handed to the care service as if the speech recogniser had heard them: during a fall
 * countdown the service treats what comes out of [events] exactly as the recogniser's result in the
 * countdown's listening path (FallCountdown.heard), and otherwise, while a check-in is open, exactly
 * as startListening's result (CheckinController.answered(text, "voice")). So an emulator journey,
 * whose microphone carries no speech, can answer the countdown with "no", a doubt or trouble (C-5.a)
 * and a check-in by voice (D1.a).
 *
 * Nothing in this source set calls [inject]. The only caller is the spoken-answer receiver in the
 * debug source set (`src/debug`), reached with `am broadcast`; a release build carries this object
 * with nothing feeding it (tests/readiness/test_watch_synthetic_fall.py keeps it that way). The
 * recogniser itself is C-17's; this replaces only what it would have returned. Pure Kotlin.
 */
object HeardInjection {
    private val flow = MutableSharedFlow<String>(extraBufferCapacity = 16)

    /** Injected answers, in order, for the service to collect. */
    val events: SharedFlow<String> get() = flow

    /** Hands the words over; false when they are blank, over [MAX_CHARS] or nothing could take them. */
    fun inject(text: String?): Boolean {
        val t = text?.trim().orEmpty()
        if (t.isEmpty() || t.length > MAX_CHARS) return false
        return flow.tryEmit(t)
    }

    /** A recogniser's single result is a short phrase; anything longer is not one. */
    const val MAX_CHARS = 200
}
