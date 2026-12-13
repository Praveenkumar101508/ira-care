package care.ira.watch.checkin

import care.ira.watch.checkin.CheckinController.Action
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** R9: the monthly SOS test is a check-in of kind `sos_test`; the Help press during it is the test's pass. */
class SosTestCheckinTest {
    private val clock = FakeClock()
    private val c = CheckinController(clock)

    @Test
    fun `during an sos test the Help press is sent as via sos_test and closes the question`() {
        c.ask("c9", SosTestWords.QUESTION, kind = SosTestWords.KIND)
        assertEquals(SosTestWords.KIND, c.openQuestionKind())
        assertEquals(listOf(Action.RequestHelp("sos_test")), c.helpPressed())
        assertNull("the test question is closed by the press", c.openCheckinId())
        assertEquals(CheckinController.State.Idle, c.state)
    }

    @Test
    fun `with no sos test open the Help press is the ordinary button`() {
        assertEquals(listOf(Action.RequestHelp("button")), c.helpPressed())
        c.ask("c1", "Have you eaten?", kind = "meal")
        assertEquals("meal", c.openQuestionKind())
        assertEquals(listOf(Action.RequestHelp("button")), c.helpPressed())
    }

    @Test
    fun `an sos test with no press is missed like any question and the words say it is a test`() {
        c.ask("c9", SosTestWords.QUESTION, kind = SosTestWords.KIND)
        clock.advance(60_000)
        assertTrue(c.tick().any { it is Action.ReportRepeated })
        clock.advance(120_000)
        assertEquals(listOf(Action.ReportMissed("c9")), c.tick())
        assertTrue(SosTestWords.QUESTION.startsWith("This is a test."))
        assertTrue(SosTestWords.isTest("sos_test"))
        assertTrue(!SosTestWords.isTest("safety"))
    }
}
