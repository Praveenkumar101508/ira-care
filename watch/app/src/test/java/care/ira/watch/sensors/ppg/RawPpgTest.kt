package care.ira.watch.sensors.ppg

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.PI
import kotlin.math.sin

/** Raw PPG windows: 8 s every 2 s, the estimator's rejections, consent first, and no source by default. */
class RawPpgTest {
    private fun pulse(seconds: Int, hz: Int = 64, bpm: Double = 72.0, from: Long = 0): List<PpgSample> =
        (0 until seconds * hz).map { i -> PpgSample(from + i * 1000L / hz, sin(2 * PI * bpm / 60 * i / hz).toFloat()) }

    private fun still(seconds: Int, hz: Int = 32, from: Long = 0): List<AccSample> =
        (0 until seconds * hz).map { i -> AccSample(from + i * 1000L / hz, 0f, 0f, 1f) }

    private fun feed(buffer: PpgWindowBuffer, ppg: List<PpgSample>, acc: List<AccSample>) {
        ReplayPpgSource(ppg, acc).start(buffer::addPpg, buffer::addAcc)
    }

    @Test fun `a clean pulse gives an 8 s window every 2 s`() {
        val windows = mutableListOf<PpgWindow>()
        val rejects = mutableListOf<PpgReject>()
        feed(PpgWindowBuffer(onWindow = { windows.add(it) }, onReject = { rejects.add(it) }), pulse(20), still(20))
        assertTrue(rejects.isEmpty())
        assertEquals(listOf(0L, 2_000L, 4_000L, 6_000L, 8_000L, 10_000L), windows.map { it.startMs })
        assertTrue(windows.all { it.seconds in 7.5..8.0 && it.ppgHz in 60.0..66.0 && it.accHz in 30.0..34.0 })
    }

    @Test fun `a gap in the PPG drops the window`() {
        val rejects = mutableListOf<PpgReject>()
        val gappy = pulse(12).filterNot { it.atMs in 3_000L..3_600L }
        feed(PpgWindowBuffer(onWindow = {}, onReject = { rejects.add(it) }), gappy, still(12))
        assertTrue(PpgReject.GAP in rejects)
    }

    @Test fun `a flat or saturated or non-finite signal is never a window`() {
        for ((samples, why) in listOf(
            pulse(10).map { it.copy(value = 0.5f) } to PpgReject.FLAT,
            pulse(10).map { it.copy(value = if (it.value > 0) 1f else -1f) } to PpgReject.SATURATED,
            pulse(10).mapIndexed { i, s -> if (i == 100) s.copy(value = Float.NaN) else s } to PpgReject.NOT_FINITE,
        )) {
            val rejects = mutableListOf<PpgReject>()
            val windows = mutableListOf<PpgWindow>()
            feed(PpgWindowBuffer(onWindow = { windows.add(it) }, onReject = { rejects.add(it) }), samples, still(10))
            assertTrue("$why expected, got $rejects", windows.isEmpty() && why in rejects)
        }
    }

    @Test fun `no accelerometer means no window`() {
        val rejects = mutableListOf<PpgReject>()
        feed(PpgWindowBuffer(onWindow = {}, onReject = { rejects.add(it) }), pulse(10), emptyList())
        assertTrue(PpgReject.NO_MOTION_DATA in rejects)
    }

    @Test fun `samples out of order are refused`() {
        val rejects = mutableListOf<PpgReject>()
        val b = PpgWindowBuffer(onWindow = {}, onReject = { rejects.add(it) })
        b.addPpg(PpgSample(1_000, 0.1f)); b.addPpg(PpgSample(900, 0.2f))
        assertEquals(listOf(PpgReject.NOT_MONOTONIC), rejects)
    }

    @Test fun `without research consent nothing is buffered, and withdrawing consent forgets what was`() {
        val windows = mutableListOf<PpgWindow>()
        val gate = PpgConsentGate(PpgWindowBuffer(onWindow = { windows.add(it) }))
        ReplayPpgSource(pulse(12), still(12)).start(gate::ppg, gate::acc)
        assertTrue(windows.isEmpty())
        gate.consented = true
        ReplayPpgSource(pulse(5), still(5)).start(gate::ppg, gate::acc)
        gate.consented = false   // withdrawn before a window was complete: the buffered 5 s are dropped
        gate.consented = true
        ReplayPpgSource(pulse(5, from = 5_000), still(5, from = 5_000)).start(gate::ppg, gate::acc)
        assertTrue(windows.isEmpty())
    }

    @Test fun `a watch without raw PPG says so and delivers nothing`() {
        var delivered = 0
        NoPpgSource.start({ delivered++ }, { delivered++ })
        assertEquals(PpgCapability.NONE, NoPpgSource.capability)
        assertEquals(0, delivered)
    }
}
