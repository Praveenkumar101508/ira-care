package care.ira.watch.queue

import care.ira.watch.api.Reading
import java.time.Instant

/**
 * Readings belong to the person who was wearing the watch when they were taken. A reading stamped
 * before the current wearer's pairing was taken for someone else (or for nobody, while unpaired), so
 * it is never queued for this wearer. The steps of the minute in which the watch changed hands are
 * stamped at the start of that minute and are therefore dropped, not split: a few steps lost rather
 * than another person's steps in this person's record (Wear emulator run 46215813146, C-21.a).
 * Pure Kotlin: tested without a watch.
 */
object WearerWindow {
    fun keep(readings: List<Reading>, pairedAtMillis: Long?): List<Reading> {
        if (pairedAtMillis == null) return readings
        return readings.filter { r ->
            val at = runCatching { Instant.parse(r.recordedAt).toEpochMilli() }.getOrNull()
            at == null || at >= pairedAtMillis
        }
    }
}
