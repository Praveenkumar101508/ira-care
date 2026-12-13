package care.ira.watch.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The screens that need an answer keep the display awake, and only those: the watch otherwise dims to
 * the watch face in seconds, and a wearer would miss "Did you fall? Help in 25 s" or who is coming.
 * The home face does not, so an idle watch dims as usual. Checked on the source, like the other UI
 * contracts (no device here).
 */
class ScreenAwakeTest {
    private val main = File("src/main/java/care/ira/watch/ui/MainActivity.kt").readText()

    private fun body(screen: String): String {
        val start = main.indexOf("private fun $screen(")
        assertTrue("no $screen", start >= 0)
        return main.substring(start, main.indexOf("\n}\n", start))
    }

    @Test
    fun `the fall countdown, the Help question, a Help request, a question and a reminder keep the screen awake`() {
        // HelpConfirmScreen: "Do you need help? Help is sent in 10 s" must stay readable until it is answered or sent (R10).
        for (screen in listOf("FallScreen", "HelpConfirmScreen", "SosScreen", "QuestionScreen", "ReminderScreen")) {
            assertTrue("$screen lets the screen dim", body(screen).contains("KeepAwake()"))
        }
    }

    @Test
    fun `the home face and the other screens let the watch dim`() {
        for (screen in listOf("FaceScreen", "Passing")) {
            assertFalse("$screen keeps the screen awake", body(screen).contains("KeepAwake()"))
        }
        assertEquals("KeepAwake is called from exactly five screens", 5, Regex("""\n\s+KeepAwake\(\)""").findAll(main).count())
    }

    @Test
    fun `keeping the screen awake is undone when the screen goes`() {
        val b = body("KeepAwake")
        assertTrue(b.contains("DisposableEffect"))
        assertTrue(b.contains("view.keepScreenOn = true"))
        assertTrue(b.contains("onDispose { view.keepScreenOn = false }"))
    }
}
