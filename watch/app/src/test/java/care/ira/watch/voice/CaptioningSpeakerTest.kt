package care.ira.watch.voice

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Captions of IRA's speech: shown while spoken and for a moment after, replaced by the next, cleared when cancelled. */
@OptIn(ExperimentalCoroutinesApi::class)
class CaptioningSpeakerTest {
    private class Recorder : Speaker {
        val spoken = mutableListOf<String>()
        var gate: CompletableDeferred<Unit>? = null
        override suspend fun speak(text: String, louder: Boolean) {
            spoken.add(text)
            gate?.await()
        }
    }

    @Test fun `the caption shows while spoken and clears after the hold`() = runTest {
        var caption: String? = null
        val inner = Recorder()
        val s = CaptioningSpeaker(inner, { caption = it }, this, holdMs = 4_000)
        s.speak("Are you OK?", louder = true)
        assertEquals("Are you OK?", caption)
        assertEquals(listOf("Are you OK?"), inner.spoken)
        advanceTimeBy(3_999); runCurrent()
        assertEquals("Are you OK?", caption)
        advanceTimeBy(2); runCurrent()
        assertNull(caption)
    }

    @Test fun `a newer sentence keeps its caption when the older one's hold ends`() = runTest {
        var caption: String? = null
        val s = CaptioningSpeaker(Recorder(), { caption = it }, this, holdMs = 4_000)
        s.speak("I'm listening.", louder = false)
        advanceTimeBy(1_000); runCurrent()
        s.speak("Sending your request for help. Stay where you are.", louder = true)
        advanceTimeBy(3_500); runCurrent()   // the first sentence's hold has ended
        assertEquals("Sending your request for help. Stay where you are.", caption)
        advanceTimeBy(1_000); runCurrent()
        assertNull(caption)
    }

    @Test fun `an interrupted sentence still has its caption cleared`() = runTest {
        var caption: String? = null
        val inner = Recorder().apply { gate = CompletableDeferred() }
        val s = CaptioningSpeaker(inner, { caption = it }, this, holdMs = 4_000)
        val job = launch { s.speak("Did you fall?", louder = true) }
        runCurrent()
        assertEquals("Did you fall?", caption)
        job.cancel()
        advanceTimeBy(4_001); runCurrent()
        assertNull(caption)
    }

    @Test fun `shutting down clears the caption`() = runTest {
        var caption: String? = "left over"
        CaptioningSpeaker(Recorder(), { caption = it }, this).shutdown()
        assertNull(caption)
    }
}
