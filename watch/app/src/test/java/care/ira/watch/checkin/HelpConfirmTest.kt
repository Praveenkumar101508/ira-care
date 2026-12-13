package care.ira.watch.checkin

import care.ira.watch.checkin.HelpConfirm.Action
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The Help confirmation (R10, D-159): after a tap, "Do you need help?" with Yes and No for a
 * configured window. The rule that matters most: NO ANSWER SENDS. Silence never cancels a request.
 */
class HelpConfirmTest {
    private val clock = FakeClock(1_000_000L)
    private val c = HelpConfirm(clock)

    @Test
    fun `a tap with a window asks the question and sends at the deadline when nobody answers`() {
        val actions = c.helpPressed("button", confirmWindowS = 10)
        assertEquals(listOf(Action.Vibrate, Action.Speak(HelpConfirm.question(10))), actions)
        assertTrue(c.state is HelpConfirm.State.Asking)
        assertEquals(10, c.secondsLeft)
        clock.advance(9_000)
        assertTrue("still waiting: nothing happens", c.tick().isEmpty())
        assertEquals(1, c.secondsLeft)
        clock.advance(1_000)
        assertEquals("silence sends, never cancels", listOf(Action.Send("button")), c.tick())
        assertEquals(HelpConfirm.State.Idle, c.state)
        assertEquals(null, c.secondsLeft)
    }

    @Test
    fun `Yes sends at once`() {
        c.helpPressed("button", confirmWindowS = 10)
        clock.advance(2_000)
        assertEquals(listOf(Action.Send("button")), c.yesPressed())
        assertEquals(HelpConfirm.State.Idle, c.state)
        assertTrue(c.tick().isEmpty())
    }

    @Test
    fun `No within the window sends nothing and tells the server it was cancelled`() {
        c.helpPressed("button", confirmWindowS = 10)
        clock.advance(3_000)
        assertEquals(listOf(Action.Cancelled("button", 10), Action.Speak(HelpConfirm.CANCELLED_LINE)), c.noPressed())
        assertEquals(HelpConfirm.State.Idle, c.state)
        clock.advance(60_000)
        assertTrue("nothing is sent later either", c.tick().isEmpty())
    }

    @Test
    fun `a second tap during the window sends at once`() {
        c.helpPressed("button", confirmWindowS = 10)
        clock.advance(1_000)
        assertEquals(listOf(Action.Send("button")), c.helpPressed("button", confirmWindowS = 10))
        assertEquals(HelpConfirm.State.Idle, c.state)
    }

    @Test
    fun `a window of zero sends at once, as the watch did before`() {
        assertEquals(listOf(Action.Send("button")), c.helpPressed("button", confirmWindowS = 0))
        assertEquals(HelpConfirm.State.Idle, c.state)
    }

    @Test
    fun `the window is clamped to the server's range and a sos test press is never questioned`() {
        assertEquals(30, HelpConfirm.windowS(99))
        assertEquals(0, HelpConfirm.windowS(-5))
        assertEquals(10, HelpConfirm.windowS(10))
        // "This is a test. Please press Help now.": the person was asked to press; asking again would be absurd.
        assertEquals(listOf(Action.Send("sos_test")), c.helpPressed("sos_test", confirmWindowS = 10))
    }

    @Test
    fun `Yes or No with no question open do nothing`() {
        assertTrue(c.yesPressed().isEmpty())
        assertTrue(c.noPressed().isEmpty())
    }

    @Test
    fun `the question says that no answer sends help`() {
        val q = HelpConfirm.question(10)
        assertTrue(q.contains("10 seconds"))
        assertTrue(q.lowercase().contains("help is sent"))
    }
}
