package care.ira.watch.platform

import care.ira.watch.api.LocationFix
import care.ira.watch.checkin.FakeClock
import care.ira.watch.outbox.Outbox
import care.ira.watch.outbox.UrgentEvent
import java.time.ZoneId
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** R16: a second way out when an urgent event has waited too long offline. Log-only by default. */
class FallbackChannelTest {
    private val clock = FakeClock(1_000_000L)
    private fun event(kind: String, createdAt: Long, key: String = "k-$kind-$createdAt") =
        UrgentEvent(key, kind, "/p", "{}", createdAt = createdAt)

    class Recording : FallbackChannel {
        val sent = mutableListOf<FallbackSummary>()
        override val name = "recording"
        override fun send(summary: FallbackSummary): Boolean { sent += summary; return true }
    }

    @Test
    fun `an urgent event pending past the threshold while offline is handed to the channel once`() {
        val channel = Recording()
        val policy = FallbackPolicy(channel, clock, fallbackAfterMs = { 120_000L }, firstName = { "Tess" })
        val help = event(Outbox.KIND_HELP, createdAt = clock.now)
        clock.advance(119_000)
        assertNull(policy.consider(listOf(help), online = false, lastFix = null))
        assertTrue(channel.sent.isEmpty())
        clock.advance(2_000)
        assertEquals(help.idempotencyKey, policy.consider(listOf(help), online = false, lastFix = null))
        assertEquals(1, channel.sent.size)
        clock.advance(600_000)
        assertNull("the same event is never sent twice", policy.consider(listOf(help), online = false, lastFix = null))
        assertEquals(1, channel.sent.size)
    }

    @Test
    fun `online, or with no urgent event, the channel is never used`() {
        val channel = Recording()
        val policy = FallbackPolicy(channel, clock, fallbackAfterMs = { 120_000L }, firstName = { "Tess" })
        val help = event(Outbox.KIND_HELP, createdAt = clock.now)
        val answer = event(Outbox.KIND_ANSWER, createdAt = clock.now)
        clock.advance(600_000)
        assertNull(policy.consider(listOf(help), online = true, lastFix = null))
        assertNull("an answer is not urgent enough for the fallback", policy.consider(listOf(answer), online = false, lastFix = null))
        assertNull(policy.consider(emptyList(), online = false, lastFix = null))
        assertTrue(channel.sent.isEmpty())
    }

    @Test
    fun `a fall start counts as urgent and the oldest urgent event goes first`() {
        val channel = Recording()
        val policy = FallbackPolicy(channel, clock, fallbackAfterMs = { 60_000L }, firstName = { "Tess" })
        val fall = event(Outbox.KIND_FALL_STARTED, createdAt = clock.now)
        val help = event(Outbox.KIND_HELP, createdAt = clock.now + 1_000)
        clock.advance(120_000)
        assertEquals(fall.idempotencyKey, policy.consider(listOf(help, fall), online = false, lastFix = null))
    }

    @Test
    fun `the log-only channel sends nothing and says so`() {
        val channel = LogOnlyFallbackChannel()
        assertFalse(channel.send(FallbackSummary("Tess", 0L, null)))
        assertEquals(0, channel.attempts)   // nothing attempted on any real medium
        assertEquals(1, channel.logged)
    }

    @Test
    fun `the message is short, names the person and the time, and never uses medical words`() {
        val at = java.time.ZonedDateTime.of(2026, 12, 11, 16, 5, 0, 0, ZoneId.of("UTC")).toInstant().toEpochMilli()
        val withFix = FallbackSummary("Tess", at, LocationFix(51.5, -0.12, 20.0)).text(ZoneId.of("UTC"))
        assertEquals("IRA CARE: Tess needs help. 16:05. Last known location 51.50000, -0.12000 (about 20 m).", withFix)
        val noFix = FallbackSummary("Tess", at, null).text(ZoneId.of("UTC"))
        assertEquals("IRA CARE: Tess needs help. 16:05. Location unknown.", noFix)
        for (word in listOf("fall", "heart", "oxygen", "injur", "medical", "stroke", "collapse")) {
            assertFalse("medical word $word", withFix.lowercase().contains(word))
        }
        assertTrue(withFix.length <= 160)
        // No name known yet: still a message, never an empty one.
        assertEquals("IRA CARE: The person wearing this watch needs help. 16:05. Location unknown.", FallbackSummary("", at, null).text(ZoneId.of("UTC")))
    }

    @Test
    fun `the SMS channel is chosen only with the build flag and a number, and sends through the given sender`() {
        val sent = mutableListOf<Pair<String, String>>()
        val sms = SmsFallbackChannel("+440000000001") { number, text -> sent += number to text; true }
        assertTrue(sms.send(FallbackSummary("Tess", 0L, null)))
        assertEquals("+440000000001", sent.single().first)
        assertTrue(sent.single().second.contains("Tess needs help"))
        assertTrue(FallbackChannels.choose(smsFlag = false, number = "+440000000001") { _, _ -> true } is LogOnlyFallbackChannel)
        assertTrue(FallbackChannels.choose(smsFlag = true, number = "") { _, _ -> true } is LogOnlyFallbackChannel)
        assertTrue(FallbackChannels.choose(smsFlag = true, number = "+440000000001") { _, _ -> true } is SmsFallbackChannel)
        // A sender that fails (no permission, no SIM) is reported as not sent, never as sent.
        assertFalse(SmsFallbackChannel("+440000000001") { _, _ -> throw SecurityException("no SEND_SMS") }.send(FallbackSummary("Tess", 0L, null)))
    }
}
