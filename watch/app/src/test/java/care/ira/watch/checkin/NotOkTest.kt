package care.ira.watch.checkin

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NotOkTest {
    @Test
    fun `the words say both things plainly and promise nothing the watch cannot keep`() {
        assertTrue(NotOk.WORDS.contains("not OK") && NotOk.WORDS.contains("do not need help"))
        // The server's own idiom for "no help needed" (care/checkins.py read_safety_answer) is in the words.
        assertTrue(NotOk.WORDS.lowercase().contains("i do not need help"))
        assertFalse(NotOk.LINE.contains("coming", ignoreCase = true))
        assertFalse(NotOk.LINE.contains("alert", ignoreCase = true))
        assertTrue(NotOk.ASK.endsWith("?"))
    }
}
