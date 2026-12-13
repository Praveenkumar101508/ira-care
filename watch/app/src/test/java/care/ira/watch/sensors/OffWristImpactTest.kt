package care.ira.watch.sensors

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** R12: a hard knock while the watch is off the wrist is reported as an impact, never as a fall. */
class OffWristImpactTest {
    private fun sample(at: Long, g: Double) = AccelSample(at, 0.0, 0.0, g)

    @Test
    fun `off the wrist an impact is an off-wrist impact and no fall`() {
        val impacts = OffWristImpact(impactG = 2.5)
        val fall = FallDetector(); fall.onWrist = false
        val event = impacts.feed(sample(1_000, 6.0), onWrist = false)
        assertEquals(OffWristImpact.Event(1_000, 6.0), event)
        assertNull("the fall path stays silent off the wrist", fall.feed(sample(1_000, 6.0)))
        // Twenty still seconds later: still no fall, and no second impact event from the same knock.
        assertNull(fall.feed(sample(22_000, 1.0)))
        assertNull(impacts.feed(sample(1_100, 4.0), onWrist = false))
    }

    @Test
    fun `on the wrist an impact goes down the fall path and is not an off-wrist impact`() {
        val impacts = OffWristImpact(impactG = 2.5)
        val fall = FallDetector(); fall.onWrist = true
        assertNull(impacts.feed(sample(1_000, 6.0), onWrist = true))
        assertTrue(fall.feed(sample(1_000, 6.0)) is FallEvent.ImpactSeen)
        // Unknown wrist state counts as worn: the fall path, never a damage report.
        assertNull(impacts.feed(sample(2_000, 6.0), onWrist = null))
    }

    @Test
    fun `a knock below the threshold is nothing and knocks are rate limited`() {
        val impacts = OffWristImpact(impactG = 2.5, quietMs = 5_000)
        assertNull(impacts.feed(sample(1_000, 2.0), onWrist = false))
        assertEquals(OffWristImpact.Event(2_000, 3.0), impacts.feed(sample(2_000, 3.0), onWrist = false))
        assertNull("a bounce within the quiet time is the same knock", impacts.feed(sample(4_000, 5.0), onWrist = false))
        assertEquals(OffWristImpact.Event(8_000, 3.1), impacts.feed(sample(8_000, 3.1), onWrist = false))
        assertEquals("impact-8000", OffWristImpact.key(OffWristImpact.Event(8_000, 3.1)))
    }
}
