package care.ira.watch.platform

import care.ira.watch.core.Clock
import care.ira.watch.outbox.Outbox
import care.ira.watch.outbox.UrgentEvent
import java.time.Instant
import java.time.ZoneId

/**
 * A second way out when the server cannot be reached (safety audit R16, D-170). A Help press or the start
 * of a fall that has waited in the outbox longer than the person's `fallback_after_s` (120 s by default,
 * from `/devices/me`), still not delivered, is handed to a [FallbackChannel]. The outbox keeps retrying
 * regardless: the fallback is in addition to the request, never instead of it.
 *
 * The only channel in any build is [LogOnlyFallbackChannel]: no SMS, no call, nothing leaves the watch,
 * and the log says so. A real second medium (an SMS to a chosen number, which needs a SIM and the SEND_SMS
 * permission) is a founder decision and is not built.
 */
interface FallbackChannel {
    val name: String
    /** True only when the notice was really handed to a medium that can reach somebody. */
    fun send(notice: FallbackNotice): Boolean
}

/**
 * What a channel is given: which urgent event, when it was raised, how long it has waited. No name, no
 * place, nothing the person said, nothing medical.
 */
data class FallbackNotice(val kind: String, val raisedAtMillis: Long, val waitedMs: Long) {
    /** The words a channel that can reach a person would carry: one SMS long. */
    fun text(zone: ZoneId = ZoneId.systemDefault()): String {
        val t = Instant.ofEpochMilli(raisedAtMillis).atZone(zone)
        val at = "%02d:%02d".format(t.hour, t.minute)
        val what = if (kind == Outbox.KIND_HELP) "Help was pressed on the watch at $at and has"
            else "The watch asked \"Are you OK?\" at $at and this has"
        return "IRA CARE: $what not reached the carers yet (${waitedMs / 60_000} min). Please check on them."
    }
}

/** Logs that a fallback would have gone, and sends nothing. The channel in every build. */
class LogOnlyFallbackChannel : FallbackChannel {
    override val name = "log_only"
    var logged = 0
        private set

    override fun send(notice: FallbackNotice): Boolean {
        logged++
        // What happened, never who: no name, no place, no key in the log.
        runCatching {
            android.util.Log.w(TAG, "fallback: ${notice.kind} has waited ${notice.waitedMs / 1000} s undelivered; " +
                "no fallback channel is configured, nothing sent")
        }
        return false
    }

    companion object { const val TAG = "IraFallback" }
}

object FallbackChannels {
    /** The channel every build uses. */
    fun default(): FallbackChannel = LogOnlyFallbackChannel()
}

/**
 * When the fallback is used: an urgent event ([URGENT_KINDS]) still in the outbox [fallbackAfterMs] after
 * it was raised, once per event, the oldest first. Being still in the outbox is the proof it has not
 * reached the server, whatever the cause (no signal, no Wi-Fi, the server down). Pure Kotlin: tested on
 * the JVM.
 */
class FallbackPolicy(
    private val channel: FallbackChannel,
    private val clock: Clock,
    private val fallbackAfterMs: () -> Long,
) {
    private val handed = mutableSetOf<String>()

    /** Events handed to the channel, and how many of those it really sent. */
    @Volatile var handedOver = 0
        private set
    @Volatile var delivered = 0
        private set

    /** The key of the event handed to the channel this time, or null when nothing was. */
    @Synchronized
    fun consider(pending: List<UrgentEvent>): String? {
        val now = clock.nowMillis()
        val after = fallbackAfterMs()
        val due = pending
            .filter { it.kind in URGENT_KINDS && it.idempotencyKey !in handed && now - it.createdAt >= after }
            .minByOrNull { it.createdAt } ?: return null
        handed += due.idempotencyKey
        handedOver++
        val sent = runCatching { channel.send(FallbackNotice(due.kind, due.createdAt, now - due.createdAt)) }.getOrDefault(false)
        if (sent) delivered++
        return due.idempotencyKey
    }

    companion object {
        val URGENT_KINDS = setOf(Outbox.KIND_HELP, Outbox.KIND_FALL_STARTED)
        /** The default `fallback_after_s`, used until the server's setting has been read. */
        const val DEFAULT_AFTER_S = 120
    }
}
