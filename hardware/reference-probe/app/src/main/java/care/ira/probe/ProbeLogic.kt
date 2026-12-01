package care.ira.probe

/**
 * The probe's arithmetic and verdicts, in plain Kotlin so the JVM tests can check them
 * (app/src/test). Nothing here touches Android.
 *
 * The pass criteria are the ones docs/hardware/REFERENCE_WATCH_PROBE.md sets for a watch to be
 * acceptable for the pilot; they repeat the motion criteria of docs/hardware/SENSOR_EVALUATION_PLAN.md
 * (mean rate 50 +/- 0.5 Hz or better, no gap over 40 ms) because the fall model needs 50 Hz.
 */
object ProbeLogic {
    const val REQUIRED_HZ = 49.5
    const val MAX_GAP_MS = 40.0
    /** An accelerometer range below 8 g clips the impacts the fall detection looks for. */
    const val MIN_ACCEL_RANGE_MS2 = 8 * 9.80665
    const val BACKGROUND_HOURS = 8.0
    /** The background service writes a heartbeat every minute; a gap over 5 minutes means it was stopped. */
    const val MAX_HEARTBEAT_GAP_MS = 5 * 60_000L
}

/** Rate and regularity of a sensor's events, from their timestamps in nanoseconds. */
data class RateStats(val events: Int, val seconds: Double, val meanHz: Double, val maxGapMs: Double, val gapsOver40Ms: Int) {
    val meetsFallModel: Boolean get() = meanHz >= ProbeLogic.REQUIRED_HZ && maxGapMs <= ProbeLogic.MAX_GAP_MS

    companion object {
        fun of(timestampsNs: List<Long>): RateStats {
            if (timestampsNs.size < 2) return RateStats(timestampsNs.size, 0.0, 0.0, 0.0, 0)
            val sorted = timestampsNs.sorted()
            val span = (sorted.last() - sorted.first()) / 1e9
            var maxGap = 0L
            var over = 0
            for (i in 1 until sorted.size) {
                val gap = sorted[i] - sorted[i - 1]
                if (gap > maxGap) maxGap = gap
                if (gap > 40_000_000L) over++
            }
            return RateStats(sorted.size, span, (sorted.size - 1) / span, maxGap / 1e6, over)
        }
    }
}

/** Root-mean-square and peak of 16-bit audio samples; the samples are never kept. */
data class Level(val rms: Double, val peak: Int) {
    companion object {
        fun of(samples: ShortArray, count: Int): Level {
            if (count <= 0) return Level(0.0, 0)
            var sum = 0.0
            var peak = 0
            for (i in 0 until count) {
                val v = samples[i].toInt()
                sum += v.toDouble() * v
                val a = if (v < 0) -v else v
                if (a > peak) peak = a
            }
            return Level(Math.sqrt(sum / count), peak)
        }
    }
}

/** Heartbeats of the background test: when it started, when each minute was written. */
data class Survival(val startedAtMs: Long, val lastBeatMs: Long, val beats: Int, val longestGapMs: Long) {
    val hours: Double get() = if (lastBeatMs <= startedAtMs) 0.0 else (lastBeatMs - startedAtMs) / 3_600_000.0
    val passed: Boolean get() = hours >= ProbeLogic.BACKGROUND_HOURS && longestGapMs <= ProbeLogic.MAX_HEARTBEAT_GAP_MS

    fun beat(nowMs: Long): Survival {
        val gap = if (beats == 0) nowMs - startedAtMs else nowMs - lastBeatMs
        return Survival(startedAtMs, nowMs, beats + 1, maxOf(longestGapMs, gap))
    }
}

/** A tiny JSON writer (org.json is not on the JVM test classpath). Only what the report needs. */
class Json {
    private val sb = StringBuilder()
    private val first = ArrayDeque<Boolean>()

    private fun sep() {
        if (first.isNotEmpty()) {
            if (!first.last()) sb.append(',')
            first[first.lastIndex] = false
        }
    }
    private fun key(k: String) { sep(); str(k); sb.append(':') }
    private fun str(s: String) {
        sb.append('"')
        for (c in s) when {
            c == '"' -> sb.append("\\\"")
            c == '\\' -> sb.append("\\\\")
            c == '\n' -> sb.append("\\n")
            c < ' ' -> sb.append(String.format("\\u%04x", c.code))
            else -> sb.append(c)
        }
        sb.append('"')
    }
    fun obj(k: String? = null, body: Json.() -> Unit): Json {
        if (k != null) key(k) else sep()
        sb.append('{'); first.addLast(true); body(); first.removeLast(); sb.append('}')
        return this
    }
    fun arr(k: String, body: Json.() -> Unit): Json {
        key(k); sb.append('['); first.addLast(true); body(); first.removeLast(); sb.append(']')
        return this
    }
    fun put(k: String, v: String?) { key(k); if (v == null) sb.append("null") else str(v) }
    fun put(k: String, v: Number?) {
        key(k)
        sb.append(
            when (v) {
                null -> "null"
                is Double -> if (v.isNaN() || v.isInfinite()) "null" else String.format(java.util.Locale.ROOT, "%.3f", v)
                is Float -> if (v.isNaN() || v.isInfinite()) "null" else String.format(java.util.Locale.ROOT, "%.3f", v.toDouble())
                else -> v.toString()
            }
        )
    }
    fun put(k: String, v: Boolean?) { key(k); sb.append(v?.toString() ?: "null") }
    fun item(v: String) { sep(); str(v) }
    override fun toString(): String = sb.toString()
}

/** Each criterion's verdict: true pass, false fail, null not yet run. */
data class Verdicts(
    val accelerometer: Boolean?,
    val accelerometerRate: Boolean?,
    val accelerometerRange: Boolean?,
    val gyroscope: Boolean?,
    val gyroscopeRate: Boolean?,
    val microphone: Boolean?,
    val speaker: Boolean?,
    val autoStartAfterReboot: Boolean?,
    val backgroundSurvival: Boolean?,
) {
    /**
     * Acceptable for the pilot only when every required criterion has run and passed. The gyroscope
     * is recorded but not required: the shipped fall model reads the accelerometer only.
     */
    val acceptable: Boolean get() = listOf(accelerometer, accelerometerRate, accelerometerRange,
        microphone, speaker, autoStartAfterReboot, backgroundSurvival).all { it == true }
}
