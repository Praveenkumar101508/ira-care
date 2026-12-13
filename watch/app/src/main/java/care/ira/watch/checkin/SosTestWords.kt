package care.ira.watch.checkin

/**
 * The Help-button test (safety audit R9, D-169): a check-in of kind `sos_test` the server schedules
 * (care/sostest.py, every 30 days by default). The watch asks the person to press Help; the press goes
 * up as the test's answer (choice [CHOICE]), which the server records as passed and never as an alert.
 * No press is a missed check-in, which the server records as a failed test and tells the carers about.
 */
object SosTestWords {
    const val KIND = "sos_test"
    const val CHOICE = "help"
    /** The server sends these words with the question; kept here for the tests and the screen. */
    const val QUESTION = "This is a test. Please press Help now."
    const val PASSED = "Thank you. Your Help button works. If you need help now, press Help again."
    const val PRESSED_LABEL = "Help button tested"
    fun isTest(kind: String?): Boolean = kind == KIND
}
