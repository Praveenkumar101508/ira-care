package care.ira.watch.sensors

/**
 * A hard knock while the watch is known to be off the wrist (R12): a watch dropped on the floor. Off
 * the wrist the fall detector stays silent on purpose (a table drop is the classic false alarm), so
 * this is reported separately, as an `impact_off_wrist` device event, never as a fall. The server
 * turns it into a notice ("the watch took a hard knock while off the wrist") so somebody checks the
 * watch still works. Pure Kotlin, fed the same samples as the detector.
 *
 * One event per knock: samples within `quietMs` of the last reported impact are the same knock
 * bouncing. The event's key is derived from its sample time (`key`), so a retry is the same event.
 */
class OffWristImpact(private val impactG: Double = 2.5, private val quietMs: Long = 5_000L) {
    data class Event(val atMillis: Long, val peakG: Double)

    private var lastAt: Long = Long.MIN_VALUE

    /** `onWrist` false means known to be off; true or unknown counts as worn and is the fall path's business. */
    fun feed(sample: AccelSample, onWrist: Boolean?): Event? {
        if (onWrist != false) return null
        val g = sample.magnitudeG
        if (g < impactG) return null
        if (lastAt != Long.MIN_VALUE && sample.atMillis - lastAt < quietMs) return null
        lastAt = sample.atMillis
        return Event(sample.atMillis, g)
    }

    companion object {
        fun key(event: Event) = "impact-${event.atMillis}"
    }
}
