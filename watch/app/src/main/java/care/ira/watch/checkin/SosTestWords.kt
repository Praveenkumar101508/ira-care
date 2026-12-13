package care.ira.watch.checkin

/**
 * The monthly SOS test (R9): a check-in of kind `sos_test` the server schedules (care/sostest.py). The
 * watch asks the person to press Help; the press goes up as a Help request `via` "sos_test", which the
 * server records as a passed test and never as an alert. No press is a missed check-in, which the
 * server records as a failed test and tells the carers about.
 */
object SosTestWords {
    const val KIND = "sos_test"
    /** The server sends these words; kept here too so the watch can say them if the text is missing. */
    const val QUESTION = "This is a test. Please press Help now."
    const val PASSED = "Thank you. Your Help button works."
    fun isTest(kind: String?): Boolean = kind == KIND
}
