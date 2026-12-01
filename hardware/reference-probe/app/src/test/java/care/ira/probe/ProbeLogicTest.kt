package care.ira.probe

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The probe's arithmetic and pass criteria (docs/hardware/REFERENCE_WATCH_PROBE.md). */
class ProbeLogicTest {
    private fun times(hz: Double, seconds: Int, dropEvery: Int = 0): List<Long> {
        val step = (1e9 / hz).toLong()
        return (0 until (hz * seconds).toInt()).filter { dropEvery == 0 || it % dropEvery != 0 || it == 0 }.map { it * step }
    }

    @Test
    fun `a steady 50 Hz stream meets the fall model's need`() {
        val r = RateStats.of(times(50.0, 60))
        assertEquals(50.0, r.meanHz, 0.01)
        assertEquals(20.0, r.maxGapMs, 0.01)
        assertEquals(0, r.gapsOver40Ms)
        assertTrue(r.meetsFallModel)
    }

    @Test
    fun `a 25 Hz stream does not`() {
        assertFalse(RateStats.of(times(25.0, 60)).meetsFallModel)
    }

    @Test
    fun `a fast stream with dropped samples fails on its gaps, not its mean`() {
        val r = RateStats.of(times(100.0, 60, dropEvery = 50).let { all -> all.filterIndexed { i, _ -> i % 50 != 7 } }
            .let { kept -> kept.filterIndexed { i, _ -> !(i in 100..104) } })
        assertTrue(r.meanHz > 49.5)
        assertTrue(r.maxGapMs > 40.0)
        assertFalse(r.meetsFallModel)
    }

    @Test
    fun `too few events give zero, not a division by zero`() {
        assertEquals(0.0, RateStats.of(listOf(5L)).meanHz, 0.0)
        assertFalse(RateStats.of(emptyList()).meetsFallModel)
    }

    @Test
    fun `microphone level from samples, which are not kept by the caller`() {
        val s = shortArrayOf(0, 100, -100, 0)
        val l = Level.of(s, 4)
        assertEquals(70.71, l.rms, 0.01)
        assertEquals(100, l.peak)
        assertEquals(0, Level.of(ShortArray(10), 10).peak)
    }

    @Test
    fun `eight hours of minute heartbeats pass, a 20-minute gap fails`() {
        var s = Survival(0, 0, 0, 0)
        for (m in 1..481) s = s.beat(m * 60_000L)
        assertTrue(s.hours >= 8.0)
        assertTrue(s.passed)
        var gap = Survival(0, 0, 0, 0)
        for (m in 1..100) gap = gap.beat(m * 60_000L)
        for (m in 120..500) gap = gap.beat(m * 60_000L)
        assertEquals(20 * 60_000L, gap.longestGapMs)
        assertFalse(gap.passed)
    }

    @Test
    fun `acceptable only when every required test ran and passed`() {
        val all = Verdicts(true, true, true, true, true, true, true, true, true)
        assertTrue(all.acceptable)
        assertTrue(all.copy(gyroscope = false, gyroscopeRate = null).acceptable)   // recorded, not required
        assertFalse(all.copy(backgroundSurvival = null).acceptable)              // not run is not a pass
        assertFalse(all.copy(speaker = false).acceptable)
        assertFalse(all.copy(accelerometerRange = false).acceptable)
    }

    @Test
    fun `the JSON writer escapes and nests`() {
        val j = Json().obj {
            put("a", "x\"y"); put("n", 1.5); put("b", true); put("z", null as String?)
            arr("l") { obj { put("k", 2) }; obj { put("k", 3) } }
        }.toString()
        assertEquals("{\"a\":\"x\\\"y\",\"n\":1.500,\"b\":true,\"z\":null,\"l\":[{\"k\":2},{\"k\":3}]}", j)
    }

    @Test
    fun `nothing measured is null, not zero`() {
        assertNull(Verdicts(null, null, null, null, null, null, null, null, null).accelerometer)
    }
}
