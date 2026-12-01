package care.ira.watch.ui

/**
 * The watch face's main line, most pressing first. Pure Kotlin, tested on the JVM.
 *
 * "All well" is a promise that someone would hear about trouble. With no connection to the
 * server the watch cannot keep it, so it says so instead: Help still works (it is saved and sent
 * when the connection is back), and nothing reassures the person that the circle is watching.
 */
object FaceText {
    const val ALL_WELL = "All well"
    const val NO_CONNECTION = "No connection.\nHelp is saved and sent when it is back."

    fun main(fallCountdown: Int?, sosText: String?, question: String?, lastAnswer: String?, visitText: String?, online: Boolean): String = when {
        fallCountdown != null -> "Did you fall? Are you OK?\nHelp in $fallCountdown s"
        sosText != null -> sosText
        question != null -> question
        // The person must know the watch cannot reach anyone: never hidden behind a thank-you or a visit.
        !online -> NO_CONNECTION
        lastAnswer != null -> "Thank you."
        visitText != null -> visitText
        else -> ALL_WELL
    }

    /** At most this many characters of a caption are drawn; the rest is cut with an ellipsis. */
    const val CAPTION_MAX = 160

    /**
     * The caption line under the main line (CaptioningSpeaker): what IRA is saying, or null. It is a
     * separate, smaller line, so the main line (a countdown, the SOS state, a question) is never hidden
     * by it; it is left out when it would only repeat the main line.
     */
    fun caption(caption: String?, mainLine: String): String? {
        val c = caption?.trim()?.replace(Regex("\\s+"), " ")
        if (c.isNullOrEmpty() || mainLine.contains(c) || c == mainLine.trim()) return null
        return if (c.length <= CAPTION_MAX) c else c.take(CAPTION_MAX - 1).trimEnd() + "…"
    }
}
