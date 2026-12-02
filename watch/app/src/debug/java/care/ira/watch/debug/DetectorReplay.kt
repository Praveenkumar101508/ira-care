package care.ira.watch.debug

import care.ira.watch.sensors.AccelSample
import care.ira.watch.sensors.FallEvent
import care.ira.watch.sensors.FallModelSpec
import care.ira.watch.sensors.FallSettings
import care.ira.watch.sensors.Inference
import care.ira.watch.sensors.RecoveringFallDetector
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlin.math.cos
import kotlin.math.sin
import kotlin.random.Random

/**
 * Debug builds only: labelled synthetic motion traces replayed through the watch's own fall detection
 * ([RecoveringFallDetector] with the model the watch runs), so a physical watch's detector and model are exercised
 * without anyone falling and without dropping the watch (docs/device/GALAXY_WATCH4_TEST_GUIDE.md, item D18).
 *
 * **What it shows and what it does not.** It shows that the detector and the TensorFlow Lite model run on this
 * watch's processor, how long each model inference takes there, and that the decisions on these fixed traces are
 * the ones the JVM tests expect. The traces are made up (the same shapes as FallDetectorTest and
 * RecoveringFallDetectorTest): nothing here measures how the watch detects real falls. Pure Kotlin, so the JVM tests
 * (src/testDebug) check the traces and the runner.
 */
object DetectorReplay {
    const val HZ = 50

    /** One trace: a name, whether a fall should be raised, the samples. */
    data class Trace(val name: String, val fallExpected: Boolean, val samples: List<AccelSample>)

    private fun g(t: Int, mag: Double) = AccelSample(t * 1000L / HZ, 0.0, 0.0, mag)

    private fun still(rnd: Random, from: Int, seconds: Int, noise: Double = 0.05) =
        (0 until seconds * HZ).map { i -> g(from + i, 1.0 + (rnd.nextDouble() - 0.5) * 2 * noise) }

    private fun moving(from: Int, seconds: Int) = (0 until seconds * HZ).map { i -> g(from + i, if (i % 10 < 5) 1.6 else 0.5) }

    /** Five quiet seconds, a short free fall, an impact of [peakG], then [after]. */
    private fun impact(rnd: Random, peakG: Double, after: (Int) -> List<AccelSample>): List<AccelSample> {
        val out = still(rnd, 0, 5).toMutableList()
        var t = out.size
        repeat(HZ / 4) { out += g(t++, 0.3) }
        out += g(t++, peakG * 0.8); out += g(t++, peakG); out += g(t++, 1.6); out += g(t++, 1.2)
        out += after(t)
        return out
    }

    /** The fixed traces, the same every run (seeded). */
    fun traces(): List<Trace> {
        val rnd = Random(20261202)
        val sitHard = still(rnd, 0, 2).toMutableList().also { out ->
            var t = out.size
            out += g(t++, 2.8); out += g(t++, 1.4)
            repeat(25 * HZ) { i -> out += g(t++, 1.0 + 0.45 * sin(i / 7.0) * (if (i % 150 < 40) 1.0 else 0.2)) }
        }
        return listOf(
            Trace("hard_fall_then_still", true, impact(rnd, 3.5) { still(rnd, it, 25) }),
            Trace("low_impact_fall_then_still", true, impact(rnd, 2.2) { still(rnd, it, 25) }),
            Trace("hard_fall_then_wrist_moving", true, impact(rnd, 3.5) { moving(it, 25) }),
            Trace("sitting_down_hard", false, sitHard),
            Trace("arm_swing_walking", false, (0 until 30 * HZ).map { i -> g(i, 1.0 + 0.6 * cos(i / 4.0)) }),
            Trace("quiet_sitting", false, still(rnd, 0, 30, noise = 0.02)),
        )
    }

    /** Counts and times every model call. */
    class TimedInference(private val inner: Inference) : Inference {
        val millis = mutableListOf<Double>()
        val probabilities = mutableListOf<Float?>()
        override fun fallProbability(window: Array<FloatArray>): Float? {
            val t0 = System.nanoTime()
            val p = inner.fallProbability(window)
            millis += (System.nanoTime() - t0) / 1e6
            probabilities += p
            return p
        }
    }

    fun run(settings: FallSettings, spec: FallModelSpec, inference: Inference?): ReplayReport {
        val results = traces().map { trace ->
            val timed = inference?.let { TimedInference(it) }
            val detector = RecoveringFallDetector(settings, spec, timed ?: Inference { null })
            val falls = detector.run(trace.samples).filterIsInstance<FallEvent.SuspectedFall>()
            TraceResult(
                trace = trace.name, fallExpected = trace.fallExpected, fallRaised = falls.isNotEmpty(),
                raisedBy = falls.firstOrNull()?.let { if (it.stillForSeconds == 0) "model" else "rules" },
                peakG = falls.firstOrNull()?.peakG, modelCalls = timed?.millis?.size ?: 0,
                probabilities = timed?.probabilities?.map { it?.toDouble() } ?: emptyList(),
                inferenceMs = timed?.millis ?: emptyList(),
            )
        }
        val all = results.flatMap { it.inferenceMs }.sorted()
        return ReplayReport(
            model = if (inference == null) "none (rules only)" else spec.provenance, threshold = spec.threshold.toDouble(),
            candidateG = spec.candidateG.toDouble(), traces = results,
            agreeWithExpected = results.count { it.fallRaised == it.fallExpected }, total = results.size,
            inferenceMsMedian = all.getOrNull(all.size / 2), inferenceMsMax = all.lastOrNull(),
        )
    }
}

@Serializable
data class TraceResult(
    val trace: String,
    @SerialName("fall_expected") val fallExpected: Boolean,
    @SerialName("fall_raised") val fallRaised: Boolean,
    @SerialName("raised_by") val raisedBy: String?,
    @SerialName("peak_g") val peakG: Double?,
    @SerialName("model_calls") val modelCalls: Int,
    val probabilities: List<Double?>,
    @SerialName("inference_ms") val inferenceMs: List<Double>,
)

@Serializable
data class ReplayReport(
    val report: String = "ira-watch-detector-replay",
    val note: String = "synthetic traces only: shows the detector and model run on this watch and how fast; " +
        "says nothing about detecting real falls",
    val model: String,
    val threshold: Double,
    @SerialName("candidate_g") val candidateG: Double,
    val traces: List<TraceResult>,
    @SerialName("agree_with_expected") val agreeWithExpected: Int,
    val total: Int,
    @SerialName("inference_ms_median") val inferenceMsMedian: Double?,
    @SerialName("inference_ms_max") val inferenceMsMax: Double?,
    val device: Map<String, String?> = emptyMap(),
    @SerialName("written_at") val writtenAt: String = "",
)
