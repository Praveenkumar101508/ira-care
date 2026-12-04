package care.ira.watch.debug

import care.ira.watch.core.WearEvents
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The ordinary-wear protocol's arithmetic (debug builds only). */
class WearLogTest {
    private val h = 3_600_000L

    @Test
    fun `counts, rates per wearing hour and per day, and gaps`() {
        val since = 0L
        val now = 48 * h                                          // two days
        val events = listOf(
            WearEvent(1 * h, WearEvents.SERVICE_STARTED),
            WearEvent(2 * h, WearEvents.SUSPECTED_FALL), WearEvent(2 * h + 20_000, WearEvents.COUNTDOWN_CANCELLED),
            WearEvent(30 * h, WearEvents.SUSPECTED_FALL), WearEvent(30 * h + 40_000, WearEvents.FALL_ESCALATED),
            WearEvent(30 * h + 41_000, WearEvents.URGENT_WAITING), WearEvent(30 * h + 90_000, WearEvents.URGENT_DELIVERED),
            WearEvent(40 * h, WearEvents.HELP_PRESSED),
            WearEvent(50 * h, WearEvents.SUSPECTED_FALL),         // after `now`: not counted
        )
        // Samples every 15 minutes except a 6-hour hole (the watch was off): 42 wearing hours.
        val samples = (0..(48 * 4)).map { it * 15 * 60_000L }.filter { it !in (10 * h + 1)..(16 * h - 1) }
            .map { BatterySample(it, 80, false) }
        val s = WearLog.summary(events, samples, since, now)
        assertEquals(2, s.suspectedFalls); assertEquals(1, s.countdownsCancelled); assertEquals(1, s.fallsEscalated)
        assertEquals(1, s.helpPressed); assertEquals(1, s.urgentDelivered); assertEquals(1, s.urgentWaiting)
        assertEquals(1, s.serviceStarts)
        assertEquals(1, s.dataGaps)
        assertEquals(6.0, s.dataGapHours, 1e-9)
        assertEquals(42.0, s.wearingHours, 1e-9)
        assertEquals(2 / 42.0, s.suspectedFallsPerWearingHour!!, 1e-9)
        assertEquals(1.0, s.suspectedFallsPerDay!!, 1e-9)
        assertEquals(0.5, s.fallsEscalatedPerDay!!, 1e-9)
        assertEquals(mapOf(WearEvents.COUNTDOWN_CANCELLED to 1, WearEvents.FALL_ESCALATED to 1, WearEvents.HELP_PRESSED to 1,
            WearEvents.SERVICE_STARTED to 1, WearEvents.SUSPECTED_FALL to 2, WearEvents.URGENT_DELIVERED to 1,
            WearEvents.URGENT_WAITING to 1), s.counts)
    }

    @Test
    fun `too short a record gives no rate`() {
        val s = WearLog.summary(listOf(WearEvent(60_000, WearEvents.SUSPECTED_FALL)), emptyList(), 0L, 10 * 60_000L)
        assertEquals(1, s.suspectedFalls)
        assertNull(s.suspectedFallsPerWearingHour)
        assertNull(s.suspectedFallsPerDay)
        assertEquals(0, s.dataGaps)
    }

    @Test
    fun `events are recorded only through an installed sink`() {
        val got = mutableListOf<String>()
        WearEvents.install(null)
        WearEvents.record(WearEvents.HELP_PRESSED)                                 // nothing installed: dropped
        WearEvents.install(object : WearEvents.Sink { override fun record(kind: String, atMs: Long) { got += kind } })
        WearEvents.record(WearEvents.SUSPECTED_FALL)
        WearEvents.install(object : WearEvents.Sink { override fun record(kind: String, atMs: Long) = throw IllegalStateException() })
        WearEvents.record(WearEvents.SUSPECTED_FALL)                               // a failing sink never throws
        WearEvents.install(null)
        assertEquals(listOf(WearEvents.SUSPECTED_FALL), got)
    }
}
