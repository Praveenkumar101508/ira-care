package care.ira.watch.checkin

/**
 * "Not OK" on a check-in question (3b). The watch first asks "Do you want help?": yes is the Help
 * button; no answers the question with these words, so the server reads a person who is not well
 * and does not want an emergency, and the family sees it on the dashboard. The watch never decides
 * on its own whether that becomes an alert: the server's reading does (care/checkins.py,
 * read_safety_answer, which knows "I do not need help").
 */
object NotOk {
    /** The answer sent, via the button. */
    const val WORDS = "I am not OK, but I do not need help."

    /** What the watch says and shows after it: true whatever the server then does. */
    const val LINE = "Thank you. Your family will see that you are not OK."

    /** The question the watch asks before anything is sent. */
    const val ASK = "Do you want help?"
}
