package care.ira.watch.health

import java.time.Instant
import java.time.ZoneId

/**
 * Blood oxygen (SpO2) on a Galaxy Watch, as a wellness reading only (D-142).
 *
 * Only a build made with the Samsung Health Sensor SDK can measure it (`BuildConfig.SPO2`; see
 * `docs/security/SAMSUNG_HEALTH_SENSOR_SDK.md`). Every other build, the AOSP watch and the emulator
 * included, has [BloodOxygen.Unavailable] and shows nothing about it.
 *
 * A reading is shown as "a wellness reading, not for medical use" and sent to the server only if
 * the person shares blood oxygen; the server stores nothing else. **Nothing here can raise an alert,
 * open a question or speak a warning**, whatever the value: blood oxygen drives nothing until it is
 * clinically validated.
 */
sealed interface Spo2Result {
    data class Reading(val percent: Int, val at: Instant) : Spo2Result
    /** The wrist moved, the signal was too weak, or no answer in time: try again, sitting still. */
    data class TryAgain(val why: String) : Spo2Result
    /** This watch or build cannot measure it. */
    data object NotAvailable : Spo2Result
}

/** One measurement at a time; [cancel] stops it and nothing is reported. */
interface Spo2Meter {
    val available: Boolean
    fun measure(onResult: (Spo2Result) -> Unit)
    fun cancel()
}

object BloodOxygen {
    /** A measurement that has not finished in this long is abandoned. */
    const val TIMEOUT_MS = 45_000L

    /** Samsung's SpO2 status codes (Samsung Health Sensor SDK, `ValueKey.SpO2Set.STATUS`). Anything
     *  not known to be a finished measurement is never treated as one. */
    const val STATUS_CALCULATING = 0
    const val STATUS_MEASUREMENT_COMPLETED = 2
    const val STATUS_DEVICE_MOVING = -4
    const val STATUS_LOW_SIGNAL = -5
    /** Samsung's own timeout status (read from a digest of Samsung's SDK guide, 11 December 2026; not yet
     *  checked against the AAR). */
    const val STATUS_TIMEOUT = -6

    const val NOTE = "A wellness reading, not for medical use."

    object Unavailable : Spo2Meter {
        override val available = false
        override fun measure(onResult: (Spo2Result) -> Unit) = onResult(Spo2Result.NotAvailable)
        override fun cancel() {}
    }

    /** What one status update from the SDK means: null while it is still measuring. */
    fun fromStatus(status: Int, percent: Int, at: Instant): Spo2Result? = when (status) {
        STATUS_CALCULATING -> null
        STATUS_MEASUREMENT_COMPLETED ->
            if (percent in 70..100) Spo2Result.Reading(percent, at) else Spo2Result.TryAgain("implausible")
        STATUS_DEVICE_MOVING -> Spo2Result.TryAgain("moving")
        STATUS_LOW_SIGNAL -> Spo2Result.TryAgain("low_signal")
        STATUS_TIMEOUT -> Spo2Result.TryAgain("timeout")
        else -> if (status < 0) Spo2Result.TryAgain("status_$status") else null
    }

    /** The line the watch shows. Never a judgement about the value: no "low", no "normal". */
    fun words(result: Spo2Result): String = when (result) {
        is Spo2Result.Reading -> "Blood oxygen ${result.percent}%. $NOTE"
        is Spo2Result.TryAgain -> when (result.why) {
            "moving" -> "Please keep your arm still and try again."
            "low_signal" -> "The watch could not get a clear reading. Wear it a little higher on your wrist and try again."
            else -> "No reading this time. Please try again, sitting still."
        }
        Spo2Result.NotAvailable -> "Blood oxygen is not available on this watch."
    }

    /** What is sent to the server's `/devices/me/health`. */
    fun toReading(r: Spo2Result.Reading): Map<String, Any> =
        mapOf("kind" to "spo2", "value" to r.percent, "recorded_at" to r.at.toString())
}

/**
 * When the watch measures by itself (periodic), on a build that can: at most [perDay] times a day,
 * [everyHours] apart, only between [fromHour] and [toHour] local time, only on the wrist, and never
 * while anything else is happening (a question, a fall countdown, a Help request, a conversation).
 * Off by default; a measurement the person starts is always allowed.
 */
data class Spo2Schedule(val perDay: Int = 3, val everyHours: Long = 4, val fromHour: Int = 9, val toHour: Int = 21) {
    fun due(now: Instant, zone: ZoneId, last: Instant?, takenToday: Int, onWrist: Boolean, busy: Boolean): Boolean {
        if (!onWrist || busy || takenToday >= perDay) return false
        val hour = now.atZone(zone).hour
        if (hour < fromHour || hour >= toHour) return false
        return last == null || now.isAfter(last.plusSeconds(everyHours * 3600))
    }
}
