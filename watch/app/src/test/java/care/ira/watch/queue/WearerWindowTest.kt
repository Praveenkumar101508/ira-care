package care.ira.watch.queue

import care.ira.watch.api.Reading
import org.junit.Assert.assertEquals
import org.junit.Test

class WearerWindowTest {
    private fun r(at: String) = Reading("steps", 4.0, at, "steps")

    @Test fun readingsStampedBeforeThisWearersPairingAreNotKept() {
        val paired = java.time.Instant.parse("2026-11-29T02:32:50Z").toEpochMilli()
        val kept = WearerWindow.keep(listOf(r("2026-11-29T02:32:00Z"), r("2026-11-29T02:32:50Z"), r("2026-11-29T02:33:00Z")), paired)
        // The minute's steps stamped at 02:32:00 straddle the hand-over: dropped, not given to this wearer.
        assertEquals(listOf("2026-11-29T02:32:50Z", "2026-11-29T02:33:00Z"), kept.map { it.recordedAt })
    }

    @Test fun aPairingFromBeforeThisRuleKeepsEverything() {
        val all = listOf(r("2026-11-29T02:32:00Z"))
        assertEquals(all, WearerWindow.keep(all, null))
    }
}
