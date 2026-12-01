package care.ira.watch.voice

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Captions of what IRA says (round 13, for people with hearing loss): every sentence the watch speaks
 * is shown as text while it is spoken and for [holdMs] after, so it can be read; the next sentence
 * replaces it at once. The caption is cleared even when speech is interrupted or cancelled (the
 * clear is scheduled in `finally`). Only IRA's own words are captioned, never what the person said.
 * Where the caption is drawn, and that it never hides an emergency, is the face's rule (FaceText.caption).
 */
class CaptioningSpeaker(
    private val inner: Speaker,
    private val show: (String?) -> Unit,
    private val scope: CoroutineScope,
    private val holdMs: Long = HOLD_MS,
) : Speaker {
    @Volatile private var generation = 0

    override suspend fun speak(text: String, louder: Boolean) {
        val mine = synchronized(this) { ++generation }
        show(text)
        try {
            inner.speak(text, louder)
        } finally {
            scope.launch {
                delay(holdMs)
                if (generation == mine) show(null)   // a newer sentence keeps its own caption
            }
        }
    }

    override fun setRate(rate: Float) = inner.setRate(rate)

    override fun shutdown() {
        show(null)
        inner.shutdown()
    }

    companion object {
        /** Long enough to finish reading a short sentence after it was spoken. */
        const val HOLD_MS = 4_000L
    }
}
