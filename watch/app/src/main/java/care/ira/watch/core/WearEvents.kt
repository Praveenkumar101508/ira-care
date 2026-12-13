package care.ira.watch.core

/**
 * Counts of what the care pathway did on this watch, for the ordinary-wear protocol
 * (docs/device/ORDINARY_WEAR_PROTOCOL.md): a suspected fall, a countdown cancelled, a fall escalated, Help
 * pressed or cancelled at "Do you need help?", an urgent event delivered or left waiting for a connection, an urgent event
 * handed to the fallback channel, the service started.
 *
 * Only the kind of event and the time are recorded: no reading, no position, no words, no name. The main app
 * records to whatever sink is installed; release builds install none, so nothing is written. The debug build
 * installs a sink at process start (care.ira.watch.debug.WearLog) and sums the record into the diagnostics
 * report.
 */
object WearEvents {
    const val SUSPECTED_FALL = "suspected_fall"
    const val COUNTDOWN_CANCELLED = "countdown_cancelled"
    const val FALL_ESCALATED = "fall_escalated"
    const val HELP_PRESSED = "help_pressed"
    /** "No, I'm fine" to "Do you need help?" (R10, D-169): a press that was not sent. */
    const val HELP_CANCELLED = "help_cancelled"
    const val URGENT_DELIVERED = "urgent_delivered"
    const val URGENT_WAITING = "urgent_waiting"
    const val SERVICE_STARTED = "service_started"
    /** Help or a fall start waited past `fallback_after_s` undelivered and went to the fallback channel (R16, D-170). */
    const val FALLBACK_HANDED = "fallback_handed"

    interface Sink {
        fun record(kind: String, atMs: Long)
    }

    @Volatile
    private var sink: Sink? = null

    fun install(s: Sink?) {
        sink = s
    }

    fun record(kind: String, atMs: Long = System.currentTimeMillis()) {
        val s = sink ?: return
        runCatching { s.record(kind, atMs) }   // a diagnostics failure never touches the care pathway
    }
}
