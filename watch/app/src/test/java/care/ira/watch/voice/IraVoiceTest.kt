package care.ira.watch.voice

import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class IraVoiceTest {

    private fun wav(samples: ShortArray, rate: Int = 24_000, channels: Int = 1, bits: Int = 16, format: Int = 1): ByteArray {
        val data = ByteBuffer.allocate(samples.size * 2).order(ByteOrder.LITTLE_ENDIAN).also { b -> samples.forEach { b.putShort(it) } }.array()
        val fmt = ByteBuffer.allocate(16).order(ByteOrder.LITTLE_ENDIAN)
            .putShort(format.toShort()).putShort(channels.toShort()).putInt(rate).putInt(rate * channels * bits / 8)
            .putShort((channels * bits / 8).toShort()).putShort(bits.toShort()).array()
        val out = ByteArrayOutputStream()
        fun chunk(id: String, body: ByteArray) {
            out.write(id.toByteArray(Charsets.US_ASCII))
            out.write(ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN).putInt(body.size).array())
            out.write(body)
        }
        out.write("RIFF".toByteArray()); out.write(ByteArray(4)); out.write("WAVE".toByteArray())
        chunk("fmt ", fmt); chunk("LIST", ByteArray(4)); chunk("data", data)
        return out.toByteArray()
    }

    @Test
    fun `the server's WAV is read, skipping chunks it does not need`() {
        val pcm = Pcm.fromWav(wav(shortArrayOf(1, -2, 3, 32767), rate = 24_000))!!
        assertEquals(24_000, pcm.sampleRate)
        assertEquals(listOf<Short>(1, -2, 3, 32767), pcm.samples.toList())
        assertEquals(0L, pcm.durationMs)
        assertEquals(1000L, Pcm.fromWav(wav(ShortArray(24_000)))!!.durationMs)
    }

    @Test
    fun `anything else is refused, so the watch says the line itself`() {
        assertNull(Pcm.fromWav(ByteArray(10)))
        assertNull(Pcm.fromWav("{\"detail\":\"no voice\"}".padEnd(60).toByteArray()))
        assertNull("stereo", Pcm.fromWav(wav(shortArrayOf(1, 2), channels = 2)))
        assertNull("8-bit", Pcm.fromWav(wav(shortArrayOf(1, 2), bits = 8)))
        assertNull("not PCM", Pcm.fromWav(wav(shortArrayOf(1, 2), format = 3)))
        assertNull("no samples", Pcm.fromWav(wav(ShortArray(0))))
        assertNull("cut short", Pcm.fromWav(wav(shortArrayOf(1, 2, 3)).copyOf(50)))
    }

    @Test
    fun `the person's pace becomes the server's speed`() {
        assertEquals(1.0f, IraVoice.speedFor(0.9f), 0.001f)
        assertEquals(0.889f, IraVoice.speedFor(0.8f), 0.001f)
        assertEquals(0.7f, IraVoice.speedFor(0.1f), 0.001f)
        assertEquals(1.3f, IraVoice.speedFor(3f), 0.001f)
    }

    @Test
    fun `the best voice is installed, needs no network, and is British where there is one`() {
        fun c(name: String, country: String, quality: Int, net: Boolean = false, missing: Boolean = false, lang: String = "en") =
            VoicePick.Candidate(name, lang, country, quality, net, missing)
        val voices = listOf(
            c("en-us-x-low", "US", 200), c("en-gb-x-net", "GB", 500, net = true), c("en-gb-x-missing", "GB", 500, missing = true),
            c("en-gb-x-normal", "GB", 300), c("en-gb-x-high", "GB", 400), c("fr-fr-x-high", "FR", 500, lang = "fr"),
        )
        assertEquals("en-gb-x-high", VoicePick.best(voices)!!.name)
        assertEquals("en-us-x-low", VoicePick.best(listOf(c("en-us-x-low", "US", 200), c("fr", "FR", 500, lang = "fr")))!!.name)
        assertNull(VoicePick.best(listOf(c("en-gb-x-net", "GB", 500, net = true))))
    }

    // ── which voice says the line ────────────────────────────────────────────────────────────

    private class Own : SpeechEngine {
        val said = mutableListOf<String>()
        var stops = 0
        var refuses = false
        override fun init(onReady: (Boolean) -> Unit) = onReady(true)
        override fun setRate(rate: Float) {}
        override fun speak(text: String, id: String, volume: Float, onDone: (String) -> Unit): Boolean {
            if (refuses) return false
            said += text; onDone(id); return true
        }
        override fun stop() { stops++ }
        override fun shutdown() {}
    }

    private class Player : PcmPlayer {
        val played = mutableListOf<Pair<Int, Float>>()
        var stops = 0
        override fun play(pcm: Pcm, volume: Float, onDone: () -> Unit) { played += pcm.samples.size to volume; onDone() }
        override fun stop() { stops++ }
    }

    private class Source(var answer: ByteArray?) : VoiceSource {
        val asked = mutableListOf<Triple<String, Float, Long>>()
        override fun fetch(text: String, speed: Float, timeoutMs: Long): ByteArray? { asked += Triple(text, speed, timeoutMs); return answer }
    }

    private fun TestScope.engine(own: Own, source: Source, player: Player, log: MutableList<String>) =
        StandardTestDispatcher(testScheduler).let { d -> HybridSpeechEngine(own, source, player, this, d, d, { log += it }) }

    @Test
    fun `an ordinary line is said in IRA's voice from the server`() = runTest {
        val own = Own(); val player = Player(); val log = mutableListOf<String>()
        val source = Source(wav(ShortArray(2400)))
        val e = engine(own, source, player, log)
        e.setRate(0.8f)
        val done = mutableListOf<String>()
        assertTrue(e.speak("I'm listening.", "1", 0.8f, { done += it }))
        advanceUntilIdle()
        assertEquals(listOf(2400 to 0.8f), player.played)
        assertEquals(emptyList<String>(), own.said)
        assertEquals(listOf("1"), done)
        assertEquals(Triple("I'm listening.", IraVoice.speedFor(0.8f), IraVoice.FETCH_BUDGET_MS), source.asked.single())
        assertTrue(log.single().startsWith("voice source=server first_sound_ms="))
        assertTrue("never the words", log.none { it.contains("listening") })
    }

    @Test
    fun `help and fall lines are always the watch's own voice, the server is not even asked`() = runTest {
        val own = Own(); val player = Player(); val source = Source(wav(ShortArray(10)))
        val e = engine(own, source, player, mutableListOf())
        val done = mutableListOf<String>()
        e.speak("Sending your request for help. Stay where you are.", "2", 1.0f, { done += it }, ownVoice = true)
        advanceUntilIdle()
        assertEquals(listOf("Sending your request for help. Stay where you are."), own.said)
        assertEquals(emptyList<Triple<String, Float, Long>>(), source.asked)
        assertEquals(listOf("2"), done)
    }

    @Test
    fun `no audio, or audio it cannot read, and the watch says it itself`() = runTest {
        for (answer in listOf<ByteArray?>(null, "not audio at all, not even close to a wav file".toByteArray())) {
            val own = Own(); val player = Player(); val log = mutableListOf<String>()
            val e = engine(own, Source(answer), player, log)
            val done = mutableListOf<String>()
            e.speak("Good. I will leave you be.", "3", 0.8f, { done += it })
            advanceUntilIdle()
            assertEquals(listOf("Good. I will leave you be."), own.said)
            assertEquals(listOf("3"), done)
            assertTrue(log.single().startsWith("voice source=watch why="))
        }
    }

    @Test
    fun `when the server fails and the watch's voice refuses too, the sentence still ends`() = runTest {
        val own = Own().apply { refuses = true }
        val e = engine(own, Source(null), Player(), mutableListOf())
        val done = mutableListOf<String>()
        e.speak("Hello.", "4", 0.8f, { done += it })
        advanceUntilIdle()
        assertEquals(listOf("4"), done)
    }

    @Test
    fun `stop stops both voices`() = runTest {
        val own = Own(); val player = Player()
        val e = engine(own, Source(null), player, mutableListOf())
        e.stop()
        assertEquals(1, own.stops); assertEquals(1, player.stops)
    }

    @Test
    fun `the speaker passes louder lines to the watch's own voice`() = runTest {
        val own = Own(); val source = Source(wav(ShortArray(10)))
        val d = StandardTestDispatcher(testScheduler)
        val s = EngineSpeaker(HybridSpeechEngine(own, source, Player(), this, d, d), null, d)
        s.speak("Stay where you are.", louder = true)
        assertEquals(listOf("Stay where you are."), own.said)
        assertEquals(0, source.asked.size)
        s.speak("How are you feeling today?", louder = false)
        assertEquals(listOf("How are you feeling today?"), source.asked.map { it.first })
    }
}
