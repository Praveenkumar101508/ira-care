package care.ira.watch.platform

import care.ira.watch.api.LocationFix
import care.ira.watch.core.Clock
import care.ira.watch.outbox.Outbox
import care.ira.watch.outbox.UrgentEvent
import java.time.ZoneId

/**
 * A second way out when the server cannot be reached (R16): an urgent event (Help, a fall) that has
 * waited in the outbox longer than `fallback_after_s` while the watch is offline is summarised and
 * handed to a [FallbackChannel]. The default channel only logs: no SMS, no call, nothing leaves the
 * watch, and the log says so. [SmsFallbackChannel] is compiled in every build but chosen only when the
 * build was made with IRA_WATCH_SMS_FALLBACK=1 and given a number (IRA_WATCH_SMS_FALLBACK_NUMBER); the
 * number is a founder decision, and the build also needs the SEND_SMS permission added to the manifest,
 * which no build in this repository has. The outbox keeps retrying regardless: the fallback is in
 * addition to the request, never instead of it.
 */
interface FallbackChannel {
    val name: String
    /** True only when something was really handed to a medium that can reach somebody. */
    fun send(summary: FallbackSummary): Boolean
}

/**
 * The words a fallback carries: who (first name), that they need help, the time, and the last known
 * position if any. Nothing medical, nothing the person said, no reason: the carers find out when they get
 * there. Short enough for one SMS.
 */
data class FallbackSummary(val firstName: String, val atMillis: Long, val location: LocationFix?) {
    fun text(zone: ZoneId = ZoneId.systemDefault()): String {
        val t = java.time.Instant.ofEpochMilli(atMillis).atZone(zone)
        val who = firstName.trim().ifEmpty { "The person wearing this watch" }
        val where = location?.let { l ->
            val about = l.accuracyM?.let { " (about ${Math.round(it)} m)" } ?: ""
            "Last known location %.5f, %.5f%s.".format(java.util.Locale.ROOT, l.latitude, l.longitude, about)
        } ?: "Location unknown."
        return "IRA CARE: $who needs help. %02d:%02d. $where".format(t.hour, t.minute)
    }
}

/** Logs that a fallback would have gone, and sends nothing. The default in every build. */
class LogOnlyFallbackChannel : FallbackChannel {
    override val name = "log_only"
    var logged = 0
        private set
    /** Always zero: this channel has no medium. Kept so a test can show nothing was attempted. */
    val attempts = 0
    override fun send(summary: FallbackSummary): Boolean {
        logged++
        // What happened, never who: no name, no position in the log.
        runCatching { android.util.Log.w(TAG, "fallback: an urgent event has waited offline past the threshold; no fallback channel is configured, nothing sent") }
        return false
    }
    companion object { const val TAG = "IraFallback" }
}

/** An SMS to one configured number, through the given sender (the platform's SmsManager on a watch). */
class SmsFallbackChannel(private val number: String, private val sender: (number: String, text: String) -> Boolean) : FallbackChannel {
    override val name = "sms"
    override fun send(summary: FallbackSummary): Boolean =
        runCatching { sender(number, summary.text()) }.getOrDefault(false)
}

object FallbackChannels {
    /** The SMS channel only with the build flag AND a number; otherwise log-only. */
    fun choose(smsFlag: Boolean, number: String, sender: (String, String) -> Boolean): FallbackChannel =
        if (smsFlag && number.isNotBlank()) SmsFallbackChannel(number.trim(), sender) else LogOnlyFallbackChannel()
}

/**
 * When the fallback is used: the oldest urgent event ([URGENT_KINDS]) that has been pending longer than
 * `fallbackAfterMs` while the watch is offline, once per event. Online, the outbox is about to deliver
 * it itself. Pure Kotlin: tested on the JVM.
 */
class FallbackPolicy(
    private val channel: FallbackChannel,
    private val clock: Clock,
    private val fallbackAfterMs: () -> Long,
    private val firstName: () -> String,
) {
    private val handed = mutableSetOf<String>()

    /** The key of the event handed to the channel this time, or null when nothing was. */
    @Synchronized
    fun consider(pending: List<UrgentEvent>, online: Boolean, lastFix: LocationFix?): String? {
        if (online) return null
        val now = clock.nowMillis()
        val due = pending.filter { it.kind in URGENT_KINDS && it.idempotencyKey !in handed && now - it.createdAt >= fallbackAfterMs() }
            .minByOrNull { it.createdAt } ?: return null
        handed += due.idempotencyKey
        runCatching { channel.send(FallbackSummary(firstName(), due.createdAt, lastFix)) }
        return due.idempotencyKey
    }

    companion object {
        val URGENT_KINDS = setOf(Outbox.KIND_HELP, Outbox.KIND_FALL_STARTED)
        /** The default `fallback_after_s`, used until the server's setting has been read. */
        const val DEFAULT_AFTER_S = 120
    }
}
