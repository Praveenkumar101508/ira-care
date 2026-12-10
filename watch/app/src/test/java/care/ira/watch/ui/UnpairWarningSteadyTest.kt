package care.ira.watch.ui

import java.io.File
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The unpair warning does not move under the person's finger. Its "readings not yet sent" sentence depends
 * on the queue, and readings go every few seconds: with the live count the sentence came and went and both
 * buttons jumped a line (emulator journey job 149442726926, 10 December 2026: two taps on Unpair, neither
 * reached it). The count is read once when the screen opens. Checked on the source, like the other UI
 * contracts (no device here).
 */
class UnpairWarningSteadyTest {
    private val main = File("src/main/java/care/ira/watch/ui/MainActivity.kt").readText()

    private fun unpairScreen(): String {
        val start = main.indexOf("private fun UnpairScreen(")
        assertTrue("no UnpairScreen", start >= 0)
        return main.substring(start, main.indexOf("\n    }\n", start))
    }

    @Test
    fun `the readings waiting count is read once when the unpair screen opens`() {
        val body = unpairScreen()
        assertTrue(body.contains("val unsent = remember { status.queued }"))
        assertTrue(body.contains("Unpairing.warning(unsent)"))
    }

    @Test
    fun `negative control the warning never reads the live queue count`() {
        assertFalse(unpairScreen().contains("Unpairing.warning(status.queued)"))
    }
}
