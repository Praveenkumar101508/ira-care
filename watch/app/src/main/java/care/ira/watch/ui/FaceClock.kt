package care.ira.watch.ui

import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale

/**
 * The clock and date on the home screen, in the watch's own locale (3b: the watch is a watch first).
 * Pure Kotlin, tested on the JVM; the activity only ticks it once a minute.
 */
object FaceClock {
    /** "16:05" or "4:05 pm", as the locale writes a short time. */
    fun time(now: LocalDateTime, locale: Locale = Locale.getDefault()): String =
        now.format(DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withLocale(locale))

    /** "Tue 9 Dec": the day of the week, the day and the month, never the year (nobody checks their wrist for the year). */
    fun date(now: LocalDateTime, locale: Locale = Locale.getDefault()): String =
        now.format(DateTimeFormatter.ofPattern("EEE d MMM", locale))

    /** How a screen reader says it: "Tuesday 9 December, 16:05". */
    fun spoken(now: LocalDateTime, locale: Locale = Locale.getDefault()): String =
        now.format(DateTimeFormatter.ofPattern("EEEE d MMMM", locale)) + ", " + time(now, locale)

    /** Milliseconds until the next whole minute, so the clock changes exactly when the minute does. */
    fun millisToNextMinute(now: LocalDateTime): Long = (60 - now.second) * 1_000L - now.nano / 1_000_000L
}
