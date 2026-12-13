package care.ira.watch.ui

/**
 * An optional hold on the Help button (R10, `help_hold_ms`): the finger stays down for the whole hold
 * before the press counts. Zero (the default) is a plain tap, as the watch has always had. The hold is
 * capped so a setting typed wrongly can never make Help unreachable. Pure Kotlin; the composable in
 * WatchButtons applies it.
 */
object HoldToHelp {
    const val MAX_HOLD_MS = 5_000L
    fun holdMs(setting: Int): Long = setting.toLong().coerceIn(0L, MAX_HOLD_MS)
    fun fires(heldMs: Long, holdMs: Long): Boolean = heldMs >= holdMs
    fun label(holdMs: Long): String = if (holdMs > 0) "Hold for help" else "Help"
    fun description(holdMs: Long): String =
        if (holdMs > 0) "Hold for help. Keep your finger on it for ${(holdMs + 999) / 1000} seconds to tell your family and carers you need them now."
        else "Help. Tells your family and carers you need them now."
}
