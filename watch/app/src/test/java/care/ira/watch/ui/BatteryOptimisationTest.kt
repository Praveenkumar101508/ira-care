package care.ira.watch.ui

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** R1: the watch asks once to be left running by the battery saver, in plain words. */
class BatteryOptimisationTest {
    @Test
    fun `asked once, and never when already allowed`() {
        assertTrue(BatteryOptimisation.shouldAsk(ignored = false, askedBefore = false))
        assertFalse(BatteryOptimisation.shouldAsk(ignored = true, askedBefore = false))
        assertFalse(BatteryOptimisation.shouldAsk(ignored = false, askedBefore = true))
        assertFalse("unknown state: do not nag", BatteryOptimisation.shouldAsk(ignored = null, askedBefore = false))
    }

    @Test
    fun `the words are plain`() {
        val words = BatteryOptimisation.WORDS.lowercase()
        assertTrue(words.contains("keep ira running"))
        assertFalse(words.contains("optimis"))
        assertFalse(words.contains("doze"))
    }
}
