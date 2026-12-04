package care.ira.watch.debug

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/**
 * Debug builds only: the device-diagnostics report (docs/device/GALAXY_WATCH4_TEST_GUIDE.md). Pure
 * Kotlin, so the JVM tests (src/testDebug) check the arithmetic; [DiagnosticsReceiver] fills it on
 * the watch.
 *
 * **No personal data:** no serial number, IMEI, account, location, contact, heart-rate value or
 * recording. Sensors are described by type, maker and rates; the microphone and speaker by whether
 * the system lists them; the battery by percentages and times; background kills by Android's own
 * exit reasons for this app's process.
 */
object DeviceDiagnostics {
    val json = Json { prettyPrint = true; encodeDefaults = true; explicitNulls = true }

    /** Battery drain per hour from the samples, counting only stretches when the watch was not charging. */
    fun drainPerHour(samples: List<BatterySample>): Drain {
        var percent = 0.0
        var ms = 0L
        for (i in 1 until samples.size) {
            val a = samples[i - 1]
            val b = samples[i]
            if (a.charging || b.charging || b.atMs <= a.atMs) continue
            // A rise without charging (a recalibration) is ignored rather than counted as a gain.
            percent += (a.percent - b.percent).coerceAtLeast(0).toDouble()
            ms += b.atMs - a.atMs
        }
        val hours = ms / 3_600_000.0
        return Drain(hours = hours, percentUsed = percent, perHour = if (hours >= 0.25) percent / hours else null)
    }

    /** Android's exit reasons for this app, counted by kind, since [sinceMs]. */
    fun exitSummary(exits: List<ExitRecord>, sinceMs: Long): Map<String, Int> =
        exits.filter { it.atMs >= sinceMs }.groupingBy { it.reason }.eachCount().toSortedMap()

    /** The reasons that mean the system or the user stopped the app while it should have been running. */
    val BACKGROUND_KILL_REASONS = setOf("LOW_MEMORY", "SIGNALED", "EXCESSIVE_RESOURCE_USAGE", "FREEZER", "OTHER", "USER_REQUESTED", "USER_STOPPED")

    fun backgroundKills(exits: List<ExitRecord>, sinceMs: Long): Int =
        exits.count { it.atMs >= sinceMs && it.reason in BACKGROUND_KILL_REASONS }

    /** android.app.ApplicationExitInfo.REASON_* as names (API 30 to 35). */
    fun reasonName(code: Int): String = when (code) {
        0 -> "UNKNOWN"; 1 -> "EXIT_SELF"; 2 -> "SIGNALED"; 3 -> "LOW_MEMORY"; 4 -> "CRASH"; 5 -> "CRASH_NATIVE"
        6 -> "ANR"; 7 -> "INITIALIZATION_FAILURE"; 8 -> "PERMISSION_CHANGE"; 9 -> "EXCESSIVE_RESOURCE_USAGE"
        10 -> "USER_REQUESTED"; 11 -> "USER_STOPPED"; 12 -> "DEPENDENCY_DIED"; 13 -> "OTHER"; 14 -> "FREEZER"
        15 -> "PACKAGE_STATE_CHANGE"; 16 -> "PACKAGE_UPDATED"
        else -> "CODE_$code"
    }

    fun maxRateHz(minDelayUs: Int): Double? = if (minDelayUs > 0) 1_000_000.0 / minDelayUs else null

    /** Measured rate of a sensor from its event timestamps (ns): mean, longest gap, gaps over 40 ms. */
    fun measuredRate(timestampsNs: List<Long>): MeasuredRate? {
        if (timestampsNs.size < 2) return null
        val t = timestampsNs.sorted()
        var maxGap = 0L
        var over = 0
        for (i in 1 until t.size) {
            val g = t[i] - t[i - 1]
            if (g > maxGap) maxGap = g
            if (g > 40_000_000L) over++
        }
        val seconds = (t.last() - t.first()) / 1e9
        return MeasuredRate(events = t.size, seconds = seconds, meanHz = (t.size - 1) / seconds,
            maxGapMs = maxGap / 1e6, gapsOver40Ms = over)
    }
}

@Serializable
data class BatterySample(val atMs: Long, val percent: Int, val charging: Boolean)

@Serializable
data class Drain(val hours: Double, @SerialName("percent_used") val percentUsed: Double, @SerialName("per_hour") val perHour: Double?)

@Serializable
data class ExitRecord(val atMs: Long, val reason: String, val importance: Int)

@Serializable
data class MeasuredRate(
    val events: Int,
    val seconds: Double,
    @SerialName("mean_hz") val meanHz: Double,
    @SerialName("max_gap_ms") val maxGapMs: Double,
    @SerialName("gaps_over_40ms") val gapsOver40Ms: Int,
)

@Serializable
data class SensorInfo(
    val type: String,
    val name: String,
    val vendor: String,
    @SerialName("max_rate_hz") val maxRateHz: Double?,
    @SerialName("max_range") val maxRange: Float,
    @SerialName("wake_up") val wakeUp: Boolean,
)

@Serializable
data class DiagnosticsReport(
    val report: String = "ira-watch-device-diagnostics",
    @SerialName("report_version") val reportVersion: Int = 2,
    @SerialName("written_at") val writtenAt: String,
    val device: Map<String, String?>,
    @SerialName("app_version") val appVersion: String,
    val sensors: List<SensorInfo>,
    @SerialName("accelerometer_at_50hz") val accelerometerAt50Hz: MeasuredRate?,
    @SerialName("gyroscope_at_50hz") val gyroscopeAt50Hz: MeasuredRate?,
    @SerialName("heart_rate_sensor") val heartRateSensor: Boolean,
    val microphone: Map<String, Boolean>,
    val speaker: Map<String, Boolean>,
    val keystore: Map<String, String?>,
    val accessibility: Map<String, Boolean>,
    val battery: Map<String, String?>,
    @SerialName("battery_drain") val batteryDrain: Drain?,
    @SerialName("battery_samples") val batterySamples: Int,
    @SerialName("diagnostics_started_at") val startedAt: String?,
    @SerialName("app_exits_since_start") val exitsSinceStart: Map<String, Int>,
    @SerialName("background_kills_since_start") val backgroundKillsSinceStart: Int,
    @SerialName("ignoring_battery_optimisations") val ignoringBatteryOptimisations: Boolean,
    @SerialName("standby_bucket") val standbyBucket: Int?,
    /** The ordinary-wear protocol's counts since diagnostics started (report version 2). */
    @SerialName("wear_events") val wearEvents: WearSummary? = null,
)
