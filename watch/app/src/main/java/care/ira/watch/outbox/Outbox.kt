package care.ira.watch.outbox

import care.ira.watch.core.Clock
import care.ira.watch.storage.AtomicFiles
import care.ira.watch.storage.LineCodec
import care.ira.watch.storage.Sealer
import care.ira.watch.storage.quarantine
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import java.io.File
import java.util.UUID

/**
 * Urgent things the watch has to tell the server: Help, a fall, "I'm OK", an
 * answer to a question. Each is written to disk BEFORE anything is sent, with
 * its own idempotency key, so it survives the service being killed, the app
 * restarting and the watch rebooting; it is removed only when the server has
 * answered. A retry re-sends the same key, and the server hands back the same
 * answer, so a flaky link never opens two alerts.
 *
 * Retries back off (5 s, 10 s, 20 s ... up to [maxBackoffMs]) and the outbox
 * is always drained before ordinary readings go up (see [Syncer]).
 *
 * One event per line, appended and synced to disk; a rewrite replaces the whole file at once
 * (care/ira/watch/storage: written to a temporary file, synced, renamed), so a crash in the
 * middle of a rewrite can never lose the events already waiting. Each line is sealed with the
 * watch's Keystore key when one is given. A line that cannot be read is moved aside, never
 * dropped. `fileFor` gives the current wearer's own file (WearerFiles), so an event can only
 * ever be sent in the name of the person it was raised for. Pure Kotlin: tested without a watch.
 */
class Outbox(
    private val fileFor: () -> File,
    private val clock: Clock = Clock.SYSTEM,
    private val maxBackoffMs: Long = 5 * 60_000L,
    private val sealer: Sealer? = null,
) {
    constructor(file: File, clock: Clock = Clock.SYSTEM, maxBackoffMs: Long = 5 * 60_000L, sealer: Sealer? = null) :
        this({ file }, clock, maxBackoffMs, sealer)

    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }

    /** Lines moved aside because they could not be read, since this outbox was opened. */
    var unreadable: Int = 0
        private set

    /** What is waiting, oldest first. Reads the file every time: the file is the truth. */
    @Synchronized
    fun pending(): List<UrgentEvent> = readAll()

    @Synchronized
    fun size(): Int = readAll().size

    /**
     * Queue an event. Returns it (with its key) so the caller can show "Sending…" for it. An event
     * whose key is already waiting is not queued twice: the one waiting is returned (a fall
     * incident's keys are derived from its id, FallOutbox, so a repeat is the same event).
     */
    @Synchronized
    fun enqueue(kind: String, path: String, body: String, idempotencyKey: String = UUID.randomUUID().toString()): UrgentEvent {
        val waiting = readAll()
        waiting.firstOrNull { it.idempotencyKey == idempotencyKey }?.let { return it }
        val now = clock.nowMillis()
        // An event that only adds to one already waiting (a late position for a Help) cannot reach the
        // server before it anyway: it waits out the queue's back-off rather than bringing the backing-off
        // Help forward (C-20.b: a position queued 4 s after a 503 sent the Help again 1 s early). Every
        // other new event is due at once and takes the queue with it (a new Help never waits, D-092).
        val queueWait = waiting.maxOfOrNull { it.nextAttemptAt }?.takeIf { it > now && it - now <= maxBackoffMs }
        val nextAttemptAt = if (kind in FOLLOWS_QUEUE && queueWait != null) queueWait else 0L
        val event = UrgentEvent(idempotencyKey, kind, path, body, createdAt = now, nextAttemptAt = nextAttemptAt)
        line(event)?.let { AtomicFiles.appendLine(fileFor(), it) }
        return event
    }

    /** Urgent events written minimised because the storage key could not be used, since this outbox was opened. */
    var degradedWrites: Int = 0
        private set

    /**
     * Sealed when the key works. When it cannot be used, the event is still written, so a Help
     * request is never lost, but minimised: what the server needs to raise the alert stays, and
     * where the person is and what they said do not. The server still opens the SOS; it says the
     * location is unavailable, which the escalation already handles.
     */
    private fun line(event: UrgentEvent): String? {
        LineCodec.sealOrNull(sealer, json.encodeToString(event))?.let { return it }
        degradedWrites++
        // A late position is nothing but where the person is: with the key unusable it is not written
        // at all, never in plain text. The Help it follows still goes, and the alert says the location
        // is unknown (C-19.c: it had been written in clear, its position at the top of its body).
        if (event.kind in NEVER_UNSEALED) return null
        return LineCodec.PLAIN + json.encodeToString(minimised(event))
    }

    /**
     * What to send now, oldest first: when any event is due, every waiting event, in order. An
     * event backing off after a failed attempt is never overtaken by a newer one (a fall's
     * "I'm OK" must reach the server before the next fall's start, D-092); the back-off delays
     * the whole queue's next attempt, not one event's place in it.
     */
    @Synchronized
    fun due(): List<UrgentEvent> {
        val now = clock.nowMillis()
        val all = readAll()
        // A wait longer than the longest back-off can only mean the clock was moved back (corrected by
        // the network or GPS, or by hand): that event is due now, or a Help would wait out the change.
        return if (all.any { it.nextAttemptAt <= now || it.nextAttemptAt - now > maxBackoffMs }) all else emptyList()
    }

    /**
     * When the queue next falls due (wall clock, ms), or null when it is empty: the service wakes the
     * drain then, so a retry goes when its back-off ends, not at the next sync (C-20.b: a third attempt
     * went 9.7 s late, waiting for the sync loop).
     */
    @Synchronized
    fun nextAttemptAt(): Long? = readAll().minOfOrNull { it.nextAttemptAt }

    /** The server answered (success or a definite refusal): forget the event. */
    @Synchronized
    fun complete(idempotencyKey: String) {
        writeAll(readAll().filter { it.idempotencyKey != idempotencyKey })
    }

    /**
     * The attempt failed for a reason worth retrying: back off. The events behind it wait as long
     * (they are sent after it, in order); an event queued later is due at once and brings the
     * whole queue with it, unless it only adds to one waiting ([FOLLOWS_QUEUE]).
     */
    @Synchronized
    fun failed(idempotencyKey: String, reason: String) {
        val now = clock.nowMillis()
        val events = readAll()
        val failed = events.firstOrNull { it.idempotencyKey == idempotencyKey } ?: return
        val attempts = failed.attempts + 1
        val until = now + minOf(maxBackoffMs, 5_000L shl minOf(attempts - 1, 12))
        writeAll(events.map { e ->
            if (e.idempotencyKey == idempotencyKey) e.copy(attempts = attempts, nextAttemptAt = until, lastError = reason.take(80))
            else e.copy(nextAttemptAt = maxOf(e.nextAttemptAt, until))
        })
    }

    private fun readAll(): List<UrgentEvent> {
        val file = fileFor()
        if (!file.exists()) return emptyList()
        val bad = mutableListOf<String>()
        val events = file.readLines().filter { it.isNotBlank() }.mapNotNull { line ->
            val event = LineCodec.decode(sealer, line)?.let { runCatching { json.decodeFromString<UrgentEvent>(it) }.getOrNull() }
            if (event == null) bad += line
            event
        }
        if (bad.isNotEmpty()) {
            // Never silently: moved to `<file>.unreadable`, counted, and the readable rest kept.
            quarantine(file, bad)
            unreadable += bad.size
            writeAll(events)
        }
        return events.sortedBy { it.createdAt }
    }

    private fun writeAll(events: List<UrgentEvent>) {
        AtomicFiles.write(fileFor(), events.mapNotNull { line(it) }.joinToString("") { it + "\n" })
    }

    companion object {
        /** Fields that say where the person is or what they said: never written unsealed. */
        val SENSITIVE_FIELDS = setOf("location", "note", "text", "latitude", "longitude", "accuracy_m")

        /** Kinds that are only sensitive data: never written unsealed, not even minimised. */
        val NEVER_UNSEALED = setOf(KIND_HELP_LOCATION)

        fun minimised(event: UrgentEvent): UrgentEvent {
            val body = runCatching { Json.parseToJsonElement(event.body).jsonObject }.getOrNull()
                ?: return event.copy(body = "{}", degraded = true)
            return event.copy(body = JsonObject(body.filterKeys { it !in SENSITIVE_FIELDS }).toString(), degraded = true)
        }

        const val KIND_HELP = "help"
        /** A position that came after its Help request (CareForegroundService.sendLateFix). */
        const val KIND_HELP_LOCATION = "help_location"
        const val KIND_FALL_STARTED = "fall_started"
        const val KIND_FALL_OK = "fall_ok"
        const val KIND_ANSWER = "checkin_answer"
        const val KIND_MISSED = "checkin_missed"
        /** "No, I'm fine" within the Help confirmation window (R10): the server records the cancellation. */
        const val KIND_HELP_CANCELLED = "help_cancelled"
        /** A hard knock while off the wrist (R12): a device event the server turns into a notice. */
        const val KIND_IMPACT_OFF_WRIST = "impact_off_wrist"
        /** The monthly SOS test's Help press (R9): the same path and body as Help, `via` "sos_test"; never shown as an SOS. */
        const val KIND_SOS_TEST = "sos_test_help"

        /** Kinds that only add to an event already waiting: queued behind a back-off, they wait it out. */
        val FOLLOWS_QUEUE = setOf(KIND_HELP_LOCATION)
    }
}

/** One urgent event on disk. `path` and `body` are exactly what the server receives. */
@Serializable
data class UrgentEvent(
    val idempotencyKey: String,
    val kind: String,
    val path: String,
    val body: String,
    /** Written unsealed and minimised (the storage key could not be used): location and words left out. */
    val degraded: Boolean = false,
    val createdAt: Long,
    val attempts: Int = 0,
    val nextAttemptAt: Long = 0L,
    val lastError: String = "",
)
