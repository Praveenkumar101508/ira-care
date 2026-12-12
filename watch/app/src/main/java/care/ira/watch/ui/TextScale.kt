package care.ira.watch.ui

/**
 * The person's text size on the face (safety audit R30, D-161): a multiple of the design sizes in
 * [WatchTokens], set in their communication profile (care/personal.py TEXT_SCALE_RANGE) and applied
 * by MainActivity to every sp at once. The range is the server's; a value outside it (an older
 * server, a hand edit) is clamped, never passed through, so the face can never shrink below the
 * sizes the emulator journeys were checked at, nor grow until Help leaves the screen.
 */
object TextScale {
    const val DEFAULT = 1.0f
    const val MIN = 1.0f
    const val MAX = 1.6f

    fun clamp(scale: Float): Float = if (scale.isNaN()) DEFAULT else scale.coerceIn(MIN, MAX)
}
