package care.ira.watch.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * I'm OK and Help never move while a screen is shown. Anything that comes and goes (IRA's words as a
 * caption, "Listening…", "Offline") is drawn by [Passing] after the last Help button, so it can only
 * grow the screen below them. Checked on the source, as the other UI contracts are (no device here).
 */
class SteadyButtonsTest {
    private val main = File("src/main/java/care/ira/watch/ui/MainActivity.kt").readText()

    private fun body(screen: String): String {
        val start = main.indexOf("private fun $screen(")
        assertTrue("no $screen", start >= 0)
        val end = main.indexOf("\n}\n", start)
        return main.substring(start, end)
    }

    @Test
    fun `on every screen the passing lines come after the Help button`() {
        for (screen in listOf("FaceScreen", "FallScreen", "SosScreen", "QuestionScreen", "ReminderScreen")) {
            val b = body(screen)
            val help = b.lastIndexOf("label = \"Help\"")
            val passing = b.indexOf("Passing(")
            assertTrue("$screen has no Help button", help >= 0)
            assertTrue("$screen draws no Passing lines", passing >= 0)
            assertTrue("$screen draws Passing lines above Help", passing > help)
        }
    }

    @Test
    fun `the caption, Listening and Offline lines are drawn only by Passing`() {
        val passing = body("Passing")
        for (line in listOf("FaceText.caption(", "Text(\"Listening…\"", "Text(\"Offline: saving for later\"")) {
            assertEquals("$line drawn more than once", 1, Regex(Regex.escape(line)).findAll(main).count())
            assertTrue("$line not in Passing", passing.contains(line))
        }
        assertFalse("MainLine still draws the caption", body("MainLine").contains("caption"))
    }
}
