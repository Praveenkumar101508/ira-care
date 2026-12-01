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
    @Test fun `with no speech engine each caption still stays up long enough to read`() = runTest {
        // The emulator image with no engine found this: speak returned at once and the next
        // sentence replaced "Stay where you are" before anyone could read it.
        val shown = mutableListOf<Pair<Long, String?>>()
        val s = CaptioningSpeaker(Recorder(), { shown.add(testScheduler.currentTime to it) }, this,
            holdMs = 4_000, now = { testScheduler.currentTime })
        s.speak("Sending your request for help. Stay where you are.", louder = true)
        s.speak("Help request received.", louder = true)
        val first = shown.first { it.second == "Sending your request for help. Stay where you are." }.first
        val next = shown.first { it.second == "Help request received." }.first
        assertEquals(CaptioningSpeaker.readingMs("Sending your request for help. Stay where you are."), next - first)
    }

    @Test fun `a working engine that takes longer than the reading time adds no wait`() = runTest {
        val slow = object : Speaker {
            override suspend fun speak(text: String, louder: Boolean) { kotlinx.coroutines.delay(5_000) }
        }
        val s = CaptioningSpeaker(slow, { }, this, now = { testScheduler.currentTime })
        val t0 = testScheduler.currentTime
        s.speak("Are you OK?", louder = true)
        assertEquals(5_000L, testScheduler.currentTime - t0)
    }

    @Test fun `reading time is a quarter second a word between one and a half and three seconds`() {
        assertEquals(1_500L, CaptioningSpeaker.readingMs("OK."))
        assertEquals(2_250L, CaptioningSpeaker.readingMs("Sending your request for help. Stay where you are."))
        assertEquals(3_000L, CaptioningSpeaker.readingMs("one two three four five six seven eight nine ten eleven twelve thirteen"))
    }
}
