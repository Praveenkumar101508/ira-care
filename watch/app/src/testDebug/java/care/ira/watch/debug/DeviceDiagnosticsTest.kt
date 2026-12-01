package care.ira.watch.debug

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The device-diagnostics arithmetic (debug builds only). */
class DeviceDiagnosticsTest {
    private val h = 3_600_000L

    @Test
    fun `drain per hour counts only the hours off the charger`() {
        val samples = listOf(
            BatterySample(0, 100, false), BatterySample(2 * h, 90, false),      // 10 % in 2 h
            BatterySample(3 * h, 95, true), BatterySample(4 * h, 100, true),    // charging: ignored
            BatterySample(5 * h, 100, false), BatterySample(7 * h, 92, false),  // 8 % in 2 h
        )
        val d = DeviceDiagnostics.drainPerHour(samples)
        assertEquals(4.0, d.hours, 1e-9)
        assertEquals(18.0, d.percentUsed, 1e-9)
        assertEquals(4.5, d.perHour!!, 1e-9)
    }

    @Test
    fun `too short a stretch gives no rate rather than a wild one`() {
        assertNull(DeviceDiagnostics.drainPerHour(listOf(BatterySample(0, 80, false), BatterySample(60_000, 79, false))).perHour)
        assertNull(DeviceDiagnostics.drainPerHour(emptyList()).perHour)
    }

    @Test
    fun `a reading that rises without charging is not counted as a gain`() {
        val d = DeviceDiagnostics.drainPerHour(listOf(BatterySample(0, 50, false), BatterySample(h, 52, false), BatterySample(2 * h, 48, false)))
        assertEquals(4.0, d.percentUsed, 1e-9)
    }

    @Test
    fun `background kills are the system's and the user's stops since the start, not crashes or self exits`() {
        val exits = listOf(
            ExitRecord(10, "LOW_MEMORY", 125), ExitRecord(20, "EXIT_SELF", 100), ExitRecord(30, "CRASH", 100),
            ExitRecord(40, "USER_REQUESTED", 400), ExitRecord(5, "LOW_MEMORY", 125),
        )
        assertEquals(2, DeviceDiagnostics.backgroundKills(exits, sinceMs = 10))
        assertEquals(mapOf("CRASH" to 1, "EXIT_SELF" to 1, "LOW_MEMORY" to 1, "USER_REQUESTED" to 1), DeviceDiagnostics.exitSummary(exits, 10))
    }

    @Test
    fun `exit reason codes are named as Android names them`() {
        assertEquals("LOW_MEMORY", DeviceDiagnostics.reasonName(3))
        assertEquals("USER_REQUESTED", DeviceDiagnostics.reasonName(10))
        assertEquals("CODE_99", DeviceDiagnostics.reasonName(99))
    }

    @Test
    fun `measured rate, longest gap and gaps over 40 ms`() {
        val t = (0 until 250).map { it * 20_000_000L }.filter { it != 100 * 20_000_000L }
        val r = DeviceDiagnostics.measuredRate(t)!!
        assertEquals(40.0, r.maxGapMs, 1e-6)
        assertEquals(0, r.gapsOver40Ms)
        assertTrue(r.meanHz in 49.0..50.0)
        assertNull(DeviceDiagnostics.measuredRate(listOf(1L)))
        assertEquals(50.0, DeviceDiagnostics.maxRateHz(20_000)!!, 1e-9)
        assertNull(DeviceDiagnostics.maxRateHz(0))
    }

    @Test
    fun `the report carries no field that could hold personal data`() {
        val fields = DiagnosticsReport.serializer().descriptor.let { d -> (0 until d.elementsCount).map { d.getElementName(it) } }
        for (bad in listOf("serial", "imei", "account", "email", "location", "contact", "heart_rate_value", "recording", "token")) {
            assertFalse("field like $bad", fields.any { it.contains(bad) })
        }
    }
}
