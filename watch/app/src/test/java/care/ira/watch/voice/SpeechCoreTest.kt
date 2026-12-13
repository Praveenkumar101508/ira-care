package care.ira.watch.voice

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.async
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class SpeechCoreTest {

    /** A recogniser that records which thread-context touched it and answers when told. */
    private class FakeRecognizer(val log: MutableList<String>) : Recognizer {
        var onResult: ((String?) -> Unit)? = null
        var onError: ((Int) -> Unit)? = null
        var preferOffline: Boolean? = null
        override fun start(preferOffline: Boolean, onResult: (String?) -> Unit, onError: (Int) -> Unit) {
            log += "start on ${Thread.currentThread().name.substringBefore(" @")}"; this.onResult = onResult; this.onError = onError
            this.preferOffline = preferOffline
        }
        override fun cancel() { log += "cancel" }
        override fun destroy() { log += "destroy" }
    }

    private class FakeFactory(val available: Boolean = true, val microphone: Boolean = true) : RecognizerFactory {
        val log = mutableListOf<String>()
        val lines = mutableListOf<String>()
        val made = mutableListOf<FakeRecognizer>()
        override fun available() = available
        override fun microphoneAllowed() = microphone
        override fun log(line: String) { lines += line }
        override fun create(): Recognizer {
            check(log.count { it == "destroy" } == made.size) { "a recogniser was created before the last one was destroyed" }
            return FakeRecognizer(log).also { made += it }
        }
    }

    @Test
    fun `an answer comes back and the recogniser is always destroyed`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val heard = async { l.listen(10_000) }
        runCurrent()
        f.made.single().onResult!!("I'm fine")
        assertEquals("I'm fine", heard.await())
        assertEquals(listOf("cancel", "destroy"), f.log.filter { it != f.log.first() })
    }

    @Test
    fun `a timeout gives up, destroys the recogniser, and a late result is ignored`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val heard = async { l.listen(5_000) }
        advanceTimeBy(6_000)
        advanceUntilIdle()
        assertNull(heard.await())
        assertTrue("destroyed on timeout", "destroy" in f.log)
        f.made.single().onResult!!("too late") // must not throw or resume anything
    }

    @Test
    fun `cancelling the listen destroys the recogniser`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val job = launch { l.listen(60_000) }
        runCurrent()
        job.cancel()
        advanceUntilIdle()
        assertTrue("destroy" in f.log)
    }

    @Test
    fun `two listens never run two recognisers at once`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val a = async { l.listen(10_000) }
        val b = async { l.listen(10_000) }
        runCurrent()
        assertEquals("the second waits for the first", 1, f.made.size)
        f.made[0].onResult!!("one")
        runCurrent()
        assertEquals(2, f.made.size)
        f.made[1].onResult!!("two")
        assertEquals("one", a.await()); assertEquals("two", b.await())
    }

    @Test
    fun `no recogniser on this watch means nothing heard, not a crash`() = runTest {
        assertNull(RecognizerListener(FakeFactory(available = false), StandardTestDispatcher(testScheduler)).listen(1_000))
    }

    @Test
    fun `an error that cannot be retried is nothing heard, at once`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val e = async { l.hear(10_000) }
        runCurrent(); f.made[0].onError!!(RecogniserErrors.BUSY)
        assertEquals(Heard(null, NotHeard.BUSY), e.await())
        assertEquals("no retry after busy", 1, f.made.size)
    }

    @Test
    fun `language unavailable, no match or an empty transcript are tried once more without prefer-offline`() = runTest {
        for (first in listOf<(FakeRecognizer) -> Unit>(
            { it.onError!!(RecogniserErrors.LANGUAGE_UNAVAILABLE) },
            { it.onError!!(RecogniserErrors.LANGUAGE_NOT_SUPPORTED) },
            { it.onError!!(RecogniserErrors.NO_MATCH) },
            { it.onResult!!("   ") },
        )) {
            val f = FakeFactory()
            val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
            val heard = async { l.hear(10_000) }
            runCurrent()
            assertEquals(true, f.made[0].preferOffline)
            first(f.made[0])
            runCurrent()
            assertEquals("no second recogniser before the pause", 1, f.made.size)
            advanceTimeBy(RecognizerListener.RETRY_PAUSE_MS + 1)
            assertEquals("a second recogniser, after the first was destroyed", 2, f.made.size)
            assertEquals(false, f.made[1].preferOffline)
            f.made[1].onResult!!("call my daughter")
            assertEquals(Heard.of("call my daughter"), heard.await())
            assertEquals(2, f.log.count { it == "destroy" })
            assertTrue(f.lines.any { it.startsWith("retry prefer_offline=false") })
        }
    }

    @Test
    fun `someone slow to start gets one more try the same way, then it gives up`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val heard = async { l.hear(20_000) }
        runCurrent(); f.made[0].onError!!(RecogniserErrors.SPEECH_TIMEOUT)
        advanceTimeBy(RecognizerListener.RETRY_PAUSE_MS + 1)
        assertEquals("one more recogniser after no speech", 2, f.made.size)
        assertEquals("the same way as the first", true, f.made[1].preferOffline)
        assertTrue(f.lines.contains("again why=no_speech_yet offline=true"))
        f.made[1].onError!!(RecogniserErrors.SPEECH_TIMEOUT)
        advanceUntilIdle()
        assertEquals(Heard(null, NotHeard.SILENCE), heard.await())
        assertEquals("only one slow-start try", 2, f.made.size)
        assertEquals(2, f.log.count { it == "destroy" })
    }

    @Test
    fun `a slow start then an answer is heard`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val heard = async { l.hear(20_000) }
        runCurrent(); f.made[0].onError!!(RecogniserErrors.SPEECH_TIMEOUT)
        advanceTimeBy(RecognizerListener.RETRY_PAUSE_MS + 1)
        f.made[1].onResult!!("I had a good sleep")
        assertEquals(Heard.of("I had a good sleep"), heard.await())
    }

    @Test
    fun `the listening window waits longer than the platform's one second`() {
        assertTrue(ListeningWindow.COMPLETE_SILENCE_MS >= 2_000)
        assertTrue(ListeningWindow.POSSIBLY_COMPLETE_SILENCE_MS in 1_500..ListeningWindow.COMPLETE_SILENCE_MS)
        assertEquals(1, ListeningWindow.SLOW_START_TRIES)
    }

    @Test
    fun `only one retry, and the reason from the second try comes back`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val heard = async { l.hear(10_000) }
        runCurrent(); f.made[0].onError!!(RecogniserErrors.LANGUAGE_UNAVAILABLE)
        advanceTimeBy(RecognizerListener.RETRY_PAUSE_MS + 1); f.made[1].onError!!(RecogniserErrors.NO_MATCH)
        assertEquals(Heard(null, NotHeard.SILENCE), heard.await())
        assertEquals(2, f.made.size)
        assertTrue(f.lines.contains("not_heard why=silence"))
    }

    @Test
    fun `the retry shares the one time limit`() = runTest {
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler))
        val heard = async { l.hear(5_000) }
        advanceTimeBy(3_000); f.made[0].onError!!(RecogniserErrors.NO_MATCH)
        advanceTimeBy(2_500)
        advanceUntilIdle()
        assertNull(heard.await().text)
        assertEquals(2, f.log.count { it == "destroy" })
    }

    @Test
    fun `without the microphone no recogniser is made and the reason says so`() = runTest {
        val f = FakeFactory(microphone = false)
        val heard = RecognizerListener(f, StandardTestDispatcher(testScheduler)).hear(5_000, allowScreen = true)
        assertEquals(Heard(null, NotHeard.NO_MICROPHONE), heard)
        assertTrue(f.made.isEmpty())
        assertTrue(f.lines.contains("refused why=no_microphone"))
    }

    private class FakeScreen(val answer: String?, val available: Boolean = true) : SpeechScreen {
        var opened = 0
        override fun available() = available
        override suspend fun recognise(timeoutMs: Long): String? { opened++; return answer }
    }

    @Test
    fun `Talk falls back to the speak-now screen when the watch has no recogniser`() = runTest {
        val screen = FakeScreen("what's the time")
        val l = RecognizerListener(FakeFactory(available = false), StandardTestDispatcher(testScheduler), screen)
        assertEquals(Heard.of("what's the time"), l.hear(5_000, allowScreen = true))
        assertEquals(1, screen.opened)
    }

    @Test
    fun `Talk falls back to the speak-now screen when neither try could use the language`() = runTest {
        val f = FakeFactory()
        val screen = FakeScreen("hello")
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler), screen)
        val heard = async { l.hear(10_000, allowScreen = true) }
        runCurrent(); f.made[0].onError!!(RecogniserErrors.LANGUAGE_UNAVAILABLE)
        advanceTimeBy(RecognizerListener.RETRY_PAUSE_MS + 1); f.made[1].onError!!(RecogniserErrors.LANGUAGE_NOT_SUPPORTED)
        assertEquals(Heard.of("hello"), heard.await())
        assertEquals(1, screen.opened)
    }

    @Test
    fun `the speak-now screen is never used for silence, for the fall countdown, or when it is missing`() = runTest {
        val screen = FakeScreen("help")
        val f = FakeFactory()
        val l = RecognizerListener(f, StandardTestDispatcher(testScheduler), screen)
        val silent = async { l.hear(10_000, allowScreen = true) }
        runCurrent(); f.made[0].onError!!(RecogniserErrors.NO_MATCH)
        advanceTimeBy(RecognizerListener.RETRY_PAUSE_MS + 1); f.made[1].onError!!(RecogniserErrors.SPEECH_TIMEOUT)
        assertEquals(NotHeard.SILENCE, silent.await().why)
        // listen() is what the fall countdown and check-ins use: never the screen.
        assertNull(RecognizerListener(FakeFactory(available = false), StandardTestDispatcher(testScheduler), screen).listen(4_000))
        val missing = RecognizerListener(FakeFactory(available = false), StandardTestDispatcher(testScheduler), FakeScreen("x", available = false))
        assertEquals(Heard(null, NotHeard.NO_RECOGNISER), missing.hear(4_000, allowScreen = true))
        assertEquals(0, screen.opened)
    }

    @Test
    fun `every reason has its own plain words`() {
        val words = NotHeard.values().filter { it != NotHeard.NONE }.map { TalkWords.notHeard(it) }
        assertEquals(words.size, words.toSet().size)
        assertTrue(TalkWords.notHeard(NotHeard.NO_MICROPHONE).contains("microphone"))
        assertEquals("I didn't catch that. Press Talk and try again.", TalkWords.notHeard(NotHeard.SILENCE))
    }

    // ── Speaking ─────────────────────────────────────────────────────────────

    private class FakeEngine(var answersReady: Boolean? = true, var finishes: Boolean = true) : SpeechEngine {
        val spoken = mutableListOf<String>()
        val volumes = mutableListOf<Float>()
        var readyCallback: ((Boolean) -> Unit)? = null
        var stops = 0
        val pending = mutableListOf<Pair<String, (String) -> Unit>>()
        override fun init(onReady: (Boolean) -> Unit) { readyCallback = onReady; answersReady?.let { onReady(it) } }
        override fun setRate(rate: Float) {}
        override fun speak(text: String, id: String, volume: Float, onDone: (String) -> Unit): Boolean {
            spoken += text
            volumes += volume
            if (finishes) onDone(id) else pending += id to onDone
            return true
        }
        override fun stop() { stops++ }
        override fun shutdown() {}
    }

    private class FakeVolume(var level: Int = 4) : VolumeControl {
        val history = mutableListOf<Int>()
        override fun current() = level
        override fun max() = 10
        override fun set(level: Int) { this.level = level; history += level }
    }

    private fun TestScope.speaker(e: SpeechEngine, v: VolumeControl? = null) = EngineSpeaker(e, v, StandardTestDispatcher(testScheduler))

    @Test
    fun `ordinary lines play at the profile volume and help lines always at the maximum`() = runTest {
        val e = FakeEngine()
        val s = speaker(e, FakeVolume())
        s.speak("Good morning.", louder = false)
        assertEquals("the volume the watch shipped with, until the profile says", listOf(EngineSpeaker.ORDINARY_VOLUME), e.volumes)
        s.setVolume(0.6f)
        s.speak("How are you?", louder = false)
        s.speak("Sending your request for help.", louder = true)
        assertEquals(listOf(0.8f, 0.6f, 1.0f), e.volumes)
        // Outside the server's range (care/personal.py VOLUME_RANGE) it is clamped, never passed through; NaN is the default.
        s.setVolume(0.1f); s.speak("a", louder = false)
        s.setVolume(3f); s.speak("b", louder = false)
        s.setVolume(Float.NaN); s.speak("c", louder = false)
        assertEquals(listOf(EngineSpeaker.MIN_VOLUME, EngineSpeaker.MAX_VOLUME, EngineSpeaker.ORDINARY_VOLUME), e.volumes.takeLast(3))
    }

    @Test
    fun `louder raises the volume for that sentence only and puts it back`() = runTest {
        val v = FakeVolume(level = 4)
        speaker(FakeEngine(), v).speak("Sending your request for help.", louder = true)
        assertEquals(listOf(10, 4), v.history)
        assertEquals(4, v.level)
    }

    @Test
    fun `a stuck engine cannot hold the caller, the sentence has a time limit and is stopped`() = runTest {
        val e = FakeEngine(finishes = false)
        val v = FakeVolume(level = 3)
        val s = speaker(e, v)
        val done = async { s.speak("Stay where you are.", louder = true) }
        advanceTimeBy(EngineSpeaker.limitFor("Stay where you are.") + 100)
        advanceUntilIdle()
        assertTrue(done.isCompleted)
        assertEquals(1, e.stops)
        assertEquals("the volume is put back even then", 3, v.level)
    }

    @Test
    fun `an engine that never becomes ready is given up on, silently and in time`() = runTest {
        val e = FakeEngine(answersReady = null)
        val s = speaker(e)
        val done = async { s.speak("Hello.", louder = false) }
        advanceTimeBy(EngineSpeaker.READY_TIMEOUT_MS + 100)
        advanceUntilIdle()
        assertTrue(done.isCompleted)
        assertTrue(e.spoken.isEmpty())
    }

    @Test
    fun `the first sentence waits for the engine to be ready instead of being lost`() = runTest {
        val e = FakeEngine(answersReady = null)
        val s = speaker(e)
        val done = async { s.speak("Good morning.", louder = false) }
        advanceTimeBy(500)
        e.readyCallback!!(true)
        advanceUntilIdle()
        assertTrue(done.isCompleted)
        assertEquals(listOf("Good morning."), e.spoken)
    }

    @Test
    fun `sentences never overlap, and each waits for its own end`() = runTest {
        val e = FakeEngine(finishes = false)
        val s = speaker(e)
        val first = async { s.speak("One.", louder = false) }
        val second = async { s.speak("Two.", louder = false) }
        advanceTimeBy(100)
        assertEquals("the second waits", listOf("One."), e.spoken)
        e.pending.removeAt(0).let { (id, done) -> done(id) }
        advanceTimeBy(100)
        assertTrue(first.isCompleted)
        assertEquals(listOf("One.", "Two."), e.spoken)
        e.pending.removeAt(0).let { (id, done) -> done(id) }
        advanceUntilIdle()
        assertTrue(second.isCompleted)
    }
}
