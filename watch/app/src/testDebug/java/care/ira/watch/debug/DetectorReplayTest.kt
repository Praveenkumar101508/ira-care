package care.ira.watch.debug

import care.ira.watch.sensors.FallModelSpec
import care.ira.watch.sensors.FallSettings
import care.ira.watch.sensors.Inference
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The replay's traces and runner on the JVM, with fake models (debug builds only). */
class DetectorReplayTest {
    private val spec = FallModelSpec(threshold = 0.9f, mean = listOf(0f, 0f, 0f, 0f), std = listOf(1f, 1f, 1f, 1f),
        mode = FallModelSpec.MODE_RECOVER, candidateG = 1.6f)

    @Test
    fun `the traces are fixed and labelled`() {
        val a = DetectorReplay.traces()
        val b = DetectorReplay.traces()
        assertEquals(a.map { it.name }, b.map { it.name })
        assertEquals(a.map { it.samples.size }, b.map { it.samples.size })
        assertEquals(3, a.count { it.fallExpected })
        assertEquals(3, a.count { !it.fallExpected })
    }

    @Test
    fun `rules alone raise the hard fall followed by stillness and nothing else`() {
        val r = DetectorReplay.run(FallSettings(), spec, null)
        val byName = r.traces.associateBy { it.trace }
        assertTrue(byName.getValue("hard_fall_then_still").fallRaised)
        assertEquals("rules", byName.getValue("hard_fall_then_still").raisedBy)
        assertFalse(byName.getValue("low_impact_fall_then_still").fallRaised)   // below the rules' 2.5 g
        assertFalse(byName.getValue("arm_swing_walking").fallRaised)
        assertFalse(byName.getValue("quiet_sitting").fallRaised)
        assertEquals(0, r.traces.sumOf { it.modelCalls })
    }

    @Test
    fun `a model that says fall raises the low-impact and moving falls, and every call is timed`() {
        val r = DetectorReplay.run(FallSettings(), spec, Inference { 0.99f })
        val byName = r.traces.associateBy { it.trace }
        assertTrue(byName.getValue("low_impact_fall_then_still").fallRaised)
        assertEquals("model", byName.getValue("low_impact_fall_then_still").raisedBy)
        assertTrue(byName.getValue("hard_fall_then_wrist_moving").fallRaised)
        assertFalse(byName.getValue("quiet_sitting").fallRaised)
        assertTrue(r.traces.sumOf { it.modelCalls } > 0)
        assertEquals(r.traces.sumOf { it.modelCalls }, r.traces.sumOf { it.inferenceMs.size })
    }

    @Test
    fun `a model that says no fall leaves only what the rules catch`() {
        val r = DetectorReplay.run(FallSettings(), spec, Inference { 0.01f })
        assertEquals(setOf("hard_fall_then_still"), r.traces.filter { it.fallRaised }.map { it.trace }.toSet())
    }

    @Test
    fun `the report says it is synthetic`() {
        val r = DetectorReplay.run(FallSettings(), spec, null)
        assertTrue(r.note.contains("synthetic") && r.note.contains("says nothing about detecting real falls"))
    }
}
