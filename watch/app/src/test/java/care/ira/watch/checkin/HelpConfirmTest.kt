package care.ira.watch.checkin

import care.ira.watch.checkin.HelpConfirm.Action
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

/**
 * "Do you need help?" after the Help button (safety audit R10, D-169). The rule that matters most:
 * NO ANSWER SENDS. Silence, or the app dying in the window, never cancels a request; only No does.
 */
class HelpConfirmTest {
    @get:Rule val tmp = TemporaryFolder()
    private val clock = FakeClock(1_000_000L)
    private val pendingFile: File by lazy { File(tmp.root, PendingHelp.FILE_NAME) }
    private val c by lazy { HelpConfirm(clock, PendingHelp(pendingFile)) }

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
        assertNull(c.secondsLeft)
        assertTrue("sent once only", c.tick().isEmpty())
    }

    @Test
    fun `Yes sends at once`() {
        c.helpPressed("button", confirmWindowS = 10)
        clock.advance(2_000)
        assertEquals(listOf(Action.Send("button")), c.yesPressed())
        assertEquals(HelpConfirm.State.Idle, c.state)
        clock.advance(20_000)
        assertTrue("never sent twice", c.tick().isEmpty())
    }

    @Test
    fun `No within the window sends nothing and says when and with what window it was cancelled`() {
        c.helpPressed("button", confirmWindowS = 10)
        clock.advance(3_000)
        assertEquals(listOf(Action.Cancelled("button", 10, 1_003_000L), Action.Speak(HelpConfirm.CANCELLED_LINE)), c.noPressed())
        assertEquals(HelpConfirm.State.Idle, c.state)
        clock.advance(60_000)
        assertTrue("nothing is sent later either", c.tick().isEmpty())
    }

    @Test
    fun `a No in the first moment is a tap still meant for Help and is ignored`() {
        c.helpPressed("button", confirmWindowS = 10)
        clock.advance(HelpConfirm.NO_GUARD_MS - 1)
        assertTrue(c.noPressed().isEmpty())
        assertTrue("still asking", c.state is HelpConfirm.State.Asking)
        clock.advance(10_000)
        assertEquals("and silence still sends", listOf(Action.Send("button")), c.tick())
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
    fun `spoken help and a fall's help are never questioned, and the window is clamped to the server's range`() {
        assertEquals(listOf(Action.Send("voice")), c.helpPressed("voice", confirmWindowS = 10))
        assertEquals(listOf(Action.Send("fall")), c.helpPressed("fall", confirmWindowS = 10))
        assertEquals(30, HelpConfirm.windowS(99))
        assertEquals(0, HelpConfirm.windowS(-5))
        assertEquals(10, HelpConfirm.windowS(10))
        val asked = c.helpPressed("button", confirmWindowS = 99)
        assertEquals(Action.Speak(HelpConfirm.question(30)), asked[1])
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

    @Test
    fun `a press the app never finished asking about is sent when the app starts again`() {
        c.helpPressed("button", confirmWindowS = 10)
        assertTrue("the press is on disk while the question is open", pendingFile.exists())
        // The process dies mid-window. A new one, on the same file:
        val after = HelpConfirm(FakeClock(1_005_000L), PendingHelp(pendingFile))
        assertEquals(listOf(Action.Send("button")), after.recover())
        assertTrue("sent once: the record is gone", after.recover().isEmpty())
        assertTrue(!pendingFile.exists())
    }

    @Test
    fun `nothing is left on disk after Yes, No or the deadline`() {
        c.helpPressed("button", 10); c.yesPressed()
        assertTrue(!pendingFile.exists())
        c.helpPressed("button", 10); clock.advance(2_000); c.noPressed()
        assertTrue(!pendingFile.exists())
        c.helpPressed("button", 10); clock.advance(10_000); c.tick()
        assertTrue(!pendingFile.exists())
        assertTrue(HelpConfirm(clock, PendingHelp(pendingFile)).recover().isEmpty())
    }

    @Test
    fun `an unreadable record still sends, so a press is never lost to a bad file`() {
        pendingFile.writeText("\u0000garbage")
        assertEquals(listOf(Action.Send("button")), HelpConfirm(clock, PendingHelp(pendingFile)).recover())
    }
}
