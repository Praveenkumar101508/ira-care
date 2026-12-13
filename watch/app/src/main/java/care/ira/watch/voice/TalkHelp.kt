package care.ira.watch.voice

/**
 * A call for help heard by the watch itself, on the Talk path (safety audit R5, D-160).
 *
 * Talk sends the words to the server, whose rules read them before any model. When the server cannot be reached,
 * or fails, the words used to be lost with it: "help, I've fallen" got "I can't reach anyone right now". Now the
 * watch reads them too, and a call for help in them opens a help request through the outbox, like the Help button,
 * so it is sent the moment the watch is back online. The watch's reading is a floor under the server's, never a
 * ceiling: with the server reachable the server decides, and this check changes nothing.
 *
 * Pure Kotlin, tested on the JVM (TalkHelpTest). The phrases are the server's `_HELP` and the plainest of its
 * `RED_FLAGS`; "I don't need help" and a question about the Help button are not calls for help, as on the server.
 * Narrower than the server in one place: the server's rules read "I fell asleep" as a red flag on purpose, because
 * asking first costs one question; the watch opens a help request, not a question, so "fell asleep" is not a call here.
 */
object TalkHelp {
    private val HELP = Regex(
        """\b(help|emergency|ambulance|999|can'?t get up|cannot get up|can'?t breathe|cannot breathe|chest pain|""" +
            """i'?ve fallen|i have fallen|i fell(?! asleep)|fallen over|on the floor|bleeding|stroke|heart attack|i'?m hurt|i am hurt|""" +
            """it hurts|i'?m stuck|i am stuck|collapsed)\b""",
        RegexOption.IGNORE_CASE,
    )
    private val NOT_A_CALL = Regex("""\b((do not|don'?t|dont) need (any )?help|help button|button for help)\b""", RegexOption.IGNORE_CASE)

    /** True when the words carry a call for help the watch should act on if the server cannot. */
    fun looksLikeHelp(text: String): Boolean {
        val t = text.replace('’', '\'')
        return HELP.containsMatchIn(NOT_A_CALL.replace(t, " "))
    }

    /** Said, louder, when the server could not be reached but the words asked for help: the truth, no promise. */
    const val HEARD_WITHOUT_SERVER =
        "I heard you ask for help. I can't reach anyone right now, so I'm sending a help request; it goes the moment I'm back online."
}
