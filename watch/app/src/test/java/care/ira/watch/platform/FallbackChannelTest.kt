package care.ira.watch.platform

import care.ira.watch.api.DeviceMe
import care.ira.watch.checkin.FakeClock
import care.ira.watch.outbox.Outbox
import care.ira.watch.outbox.UrgentEvent
import java.time.ZoneId
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * R16 (D-170): a second way out when an urgent event has waited too long without reaching the server.
 * The only channel in any build is log-only: it sends nothing, and says so.
 */
class FallbackChannelTest {
    private val clock = FakeClock(1_000_000L)
    private fun event(kind: String, createdAt: Long, key: String = "k-$kind-$createdAt") =
        UrgentEvent(key, kind, "/p", "{}", createdAt = createdAt)

    class Recording : FallbackChannel {
        val sent = mutableListOf<FallbackNotice>()
        override val name = "recording"
        override fun send(notice: FallbackNotice): Boolean { sent += notice; return true }
    }

    @Test
    fun `an urgent event still waiting past the threshold is handed to the channel once`() {
        val channel = Recording()
        val policy = FallbackPolicy(channel, clock, fallbackAfterMs = { 120_000L })
        val help = event(Outbox.KIND_HELP, createdAt = clock.now)
        clock.advance(119_000)
        assertNull(policy.consider(listOf(help)))
        assertTrue(channel.sent.isEmpty())
        clock.advance(1_000)
        assertEquals(help.idempotencyKey, policy.consider(listOf(help)))
        assertEquals(listOf(FallbackNotice(Outbox.KIND_HELP, help.createdAt, 120_000L)), channel.sent)
        clock.advance(600_000)
        assertNull("the same event is never handed over twice", policy.consider(listOf(help)))
        assertEquals(1, channel.sent.size)
    }

    @Test
    fun `an answer, a cancellation or an empty outbox never uses the channel`() {
        val channel = Recording()
        val policy = FallbackPolicy(channel, clock, fallbackAfterMs = { 120_000L })
        val waiting = listOf(Outbox.KIND_ANSWER, Outbox.KIND_MISSED, Outbox.KIND_HELP_CANCELLED, Outbox.KIND_FALL_OK, Outbox.KIND_HELP_LOCATION)
            .map { event(it, createdAt = clock.now) }
        clock.advance(600_000)
        assertNull(policy.consider(waiting))
        assertNull(policy.consider(emptyList()))
        assertTrue(channel.sent.isEmpty())
    }

    @Test
    fun `a fall start counts as urgent and the oldest urgent event goes first, then the next`() {
        val channel = Recording()
        val policy = FallbackPolicy(channel, clock, fallbackAfterMs = { 60_000L })
        val fall = event(Outbox.KIND_FALL_STARTED, createdAt = clock.now)
        val help = event(Outbox.KIND_HELP, createdAt = clock.now + 1_000)
        clock.advance(120_000)
        assertEquals(fall.idempotencyKey, policy.consider(listOf(help, fall)))
        assertEquals(help.idempotencyKey, policy.consider(listOf(help, fall)))
        assertNull(policy.consider(listOf(help, fall)))
    }

    @Test
    fun `the threshold is read each time, so a new setting applies at once`() {
        var afterMs = 600_000L
        val channel = Recording()
        val policy = FallbackPolicy(channel, clock, fallbackAfterMs = { afterMs })
        val help = event(Outbox.KIND_HELP, createdAt = clock.now)
        clock.advance(60_000)
        assertNull(policy.consider(listOf(help)))
        afterMs = 30_000L
        assertEquals(help.idempotencyKey, policy.consider(listOf(help)))
    }

    @Test
    fun `a channel that throws is reported as not sent and the policy carries on`() {
        val policy = FallbackPolicy(object : FallbackChannel {
            override val name = "broken"
            override fun send(notice: FallbackNotice): Boolean = throw IllegalStateException("no medium")
        }, clock, fallbackAfterMs = { 1_000L })
        val help = event(Outbox.KIND_HELP, createdAt = clock.now)
        clock.advance(2_000)
        assertEquals(help.idempotencyKey, policy.consider(listOf(help)))
        assertEquals(1, policy.handedOver)
        assertEquals(0, policy.delivered)
    }

    @Test
    fun `the log-only channel sends nothing, says so, and is the channel every build uses`() {
        val channel = LogOnlyFallbackChannel()
        assertFalse(channel.send(FallbackNotice(Outbox.KIND_HELP, 0L, 120_000L)))
        assertEquals(1, channel.logged)
        assertEquals("log_only", FallbackChannels.default().name)
        assertTrue(FallbackChannels.default() is LogOnlyFallbackChannel)
    }

    @Test
    fun `the words a channel would carry are short, give the time, and say nothing medical`() {
        val at = java.time.ZonedDateTime.of(2026, 12, 13, 16, 5, 0, 0, ZoneId.of("UTC")).toInstant().toEpochMilli()
        val help = FallbackNotice(Outbox.KIND_HELP, at, 130_000L).text(ZoneId.of("UTC"))
        assertEquals("IRA CARE: Help was pressed on the watch at 16:05 and has not reached the carers yet (2 min). Please check on them.", help)
        val fall = FallbackNotice(Outbox.KIND_FALL_STARTED, at, 125_000L).text(ZoneId.of("UTC"))
        assertEquals("IRA CARE: The watch asked \"Are you OK?\" at 16:05 and this has not reached the carers yet (2 min). Please check on them.", fall)
        for (text in listOf(help, fall)) {
            assertTrue(text.length <= 160)
            for (word in listOf("fall", "heart", "oxygen", "injur", "medical", "stroke", "collapse", "emergency")) {
                assertFalse("$word in $text", text.lowercase().contains(word))
            }
        }
    }

    @Test
    fun `the watch reads its fallback wait and keeps 120 seconds when the server says nothing`() {
        val json = Json { ignoreUnknownKeys = true }
        val me = json.decodeFromString(DeviceMe.serializer(), """{"id":"d1","status":"paired","fallback":{"fallback_after_s":300}}""")
        assertEquals(300, me.fallback.afterS)
        assertEquals(120, json.decodeFromString(DeviceMe.serializer(), """{"id":"d1","status":"paired"}""").fallback.afterS)
        assertEquals(120, FallbackPolicy.DEFAULT_AFTER_S)
    }

    @Test
    fun `the service hands waiting urgent events to the fallback on every tick, and the wait comes from the server`() {
        // Checked on the source, like the other service contracts (no device here).
        val service = java.io.File("src/main/java/care/ira/watch/service/CareForegroundService.kt").readText()
        val loop = service.substring(service.indexOf("private suspend fun mainLoop("), service.indexOf("private suspend fun currentCoroutineIsActive("))
        assertTrue("the main loop considers the outbox", loop.contains("deps.fallback.consider(deps.outbox.pending())"))
        val deps = java.io.File("src/main/java/care/ira/watch/service/CareDependencies.kt").readText()
        assertTrue("log-only in every build", deps.contains("FallbackChannels.default()"))
        assertTrue("the wait is the server's, kept in range", deps.contains("fallbackSettings.afterS.coerceIn(30, 900) * 1000L"))
        val sync = java.io.File("src/main/java/care/ira/watch/service/SyncWorker.kt").readText()
        assertTrue(sync.contains("deps.fallbackSettings = me.value.fallback"))
        for (flavour in listOf("main", "wearos", "aosp", "debug")) {
            val manifest = java.io.File("src/$flavour/AndroidManifest.xml").readText()
            assertFalse("no build sends SMS ($flavour)", manifest.contains("SEND_SMS"))
        }
    }
}
