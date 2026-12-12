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
 *
 * Each caption stays up for at least its reading time ([readingMs]) before the next sentence can replace
 * it. Without this, a watch whose speech engine is missing or failing (speak returns at once) showed
 * "Sending your request for help. Stay where you are." for no time at all before the next sentence
 * replaced it: the very case captions are for. With a working engine the sentence takes longer to say
 * than to read, so nothing waits.
 */
class CaptioningSpeaker(
    private val inner: Speaker,
    private val show: (String?) -> Unit,
    private val scope: CoroutineScope,
    private val holdMs: Long = HOLD_MS,
    private val now: () -> Long = { System.nanoTime() / 1_000_000 },
) : Speaker {
    @Volatile private var generation = 0

    override suspend fun speak(text: String, louder: Boolean) {
        val mine = synchronized(this) { ++generation }
        show(text)
        val started = now()
        try {
            inner.speak(text, louder)
            val left = readingMs(text) - (now() - started)
            if (left > 0) delay(left)
        } finally {
            scope.launch {
                delay(holdMs)
                if (generation == mine) show(null)   // a newer sentence keeps its own caption
            }
        }
    }

    override fun setRate(rate: Float) = inner.setRate(rate)

    override fun setVolume(volume: Float) = inner.setVolume(volume)

    override fun shutdown() {
        show(null)
        inner.shutdown()
    }

    companion object {
        /** Long enough to finish reading a short sentence after it was spoken. */
        const val HOLD_MS = 4_000L

        /** A quarter of a second a word (an unhurried 240 words a minute), between 1.5 and 3 seconds. */
        fun readingMs(text: String): Long {
            val words = text.trim().split(Regex("\\s+")).count { it.isNotEmpty() }
            return (words * 250L).coerceIn(1_500L, 3_000L)
        }
    }
}
