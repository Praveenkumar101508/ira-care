package care.ira.watch.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** R10: an optional hold on the Help button (help_hold_ms). Zero means a plain tap, as before. */
class HoldToHelpTest {
    @Test
    fun `a hold fires when the finger stays down for the whole hold time`() {
        assertTrue(HoldToHelp.fires(heldMs = 2_000, holdMs = 2_000))
        assertTrue(HoldToHelp.fires(heldMs = 2_500, holdMs = 2_000))
        assertFalse(HoldToHelp.fires(heldMs = 1_900, holdMs = 2_000))
    }

    @Test
    fun `zero or a negative setting is a plain tap and the hold is capped`() {
        assertEquals(0L, HoldToHelp.holdMs(0))
        assertEquals(0L, HoldToHelp.holdMs(-1))
        assertEquals(2_000L, HoldToHelp.holdMs(2_000))
        assertEquals(5_000L, HoldToHelp.holdMs(99_000))
        assertTrue(HoldToHelp.fires(heldMs = 0, holdMs = 0))
    }

    @Test
    fun `the label tells the person to hold when a hold is set`() {
        assertEquals("Help", HoldToHelp.label(0))
        assertEquals("Hold for help", HoldToHelp.label(2_000))
        assertTrue(HoldToHelp.description(2_000).contains("Hold"))
    }
}
