package care.ira.watch.checkin

import care.ira.watch.checkin.CheckinController.Action
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * R9 (D-169): the Help-button test is a check-in of kind `sos_test`. The Help press during it is the
 * test's answer (choice "help"), never a request for help; any other answer, or none, the server
 * records as a failed test.
 */
class SosTestCheckinTest {
    private val clock = FakeClock()
    private val c = CheckinController(clock)

    @Test
    fun `during the test the Help press answers it and closes the question`() {
        c.ask("c9", SosTestWords.QUESTION, kind = SosTestWords.KIND)
        assertEquals(SosTestWords.KIND, c.openQuestionKind())
        assertEquals(listOf(Action.ReportAnswer("c9", "", "button", SosTestWords.CHOICE), Action.TestPassed), c.helpPressed())
        assertNull("the test question is closed by the press", c.openCheckinId())
        assertEquals("a second press is a real request", listOf(Action.RequestHelp("button")), c.helpPressed())
    }

    @Test
    fun `with no test open the Help press is the ordinary button`() {
        assertEquals(listOf(Action.RequestHelp("button")), c.helpPressed())
        c.ask("c1", "Have you eaten?", kind = "meal")
        assertEquals("meal", c.openQuestionKind())
        assertEquals(listOf(Action.RequestHelp("button")), c.helpPressed())
        assertEquals("the question stays open", "c1", c.openCheckinId())
    }

    @Test
    fun `a test with no press is missed like any question, and the kind survives the repeat`() {
        c.ask("c9", SosTestWords.QUESTION, kind = SosTestWords.KIND)
        clock.advance(60_000)
        assertTrue(c.tick().any { it is Action.ReportRepeated })
        assertEquals(SosTestWords.KIND, c.openQuestionKind())
        clock.advance(120_000)
        assertEquals(listOf(Action.ReportMissed("c9")), c.tick())
        assertTrue(SosTestWords.QUESTION.startsWith("This is a test."))
    }

    @Test
    fun `spoken help during the test is a real request for help`() {
        c.ask("c9", SosTestWords.QUESTION, kind = SosTestWords.KIND)
        val actions = c.answered("help me", "voice")
        assertTrue(actions.contains(Action.RequestHelp("voice")))
    }
}
