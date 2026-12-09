package care.ira.watch.ui

import java.io.File
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The watch has no instrumentation run here (no device), so the accessibility
 * contract is checked on the source: every button on the home screen carries a
 * content description, the status text is a live region, and the buttons are
 * at least 44 dp tall. A real screen-reader pass on a watch is still owed.
 */
class AccessibilityTest {
    private val source = File("src/main/java/care/ira/watch/ui/MainActivity.kt").readText()

    @Test
    fun `every home screen button has a content description`() {
        val home = source.substringAfter("fun HomeScreen(")
        val buttons = Regex("Button\\(").findAll(home).count()
        // A literal, or a description carried by the choice itself (ReminderChoice.description,
        // proved non-empty for every choice in ReminderButtonsTest).
        val described = Regex("contentDescription = (\"|choice\\.description)").findAll(home).count()
        assertTrue("buttons=$buttons described=$described", buttons >= 3 && described >= buttons)
    }

    @Test
    fun `the status text is announced as it changes and the buttons are large enough`() {
        assertTrue(source.contains("liveRegion = LiveRegionMode.Assertive"))
        assertTrue(Regex("height\\((2\\d|3\\d)\\.dp\\)").findAll(source.substringAfter("fun HomeScreen(")).none())
    }

    /**
     * Every full-width control on every screen, not only the home screen: the pairing screen's Test
     * server button (32 dp), and the test-server screen's Save (40 dp) and Back (36 dp), were under the
     * 44 dp minimum the emulator journey's accessibility check applies (scripts/emulator/watch_smoke.py,
     * MIN_TARGET_DP), found by the button sweep of 8 December 2026. Spacers use Modifier.height alone,
     * so fillMaxWidth().height(…) is the shape of a control, on the main and the debug sources alike.
     */
    @Test
    fun `every full-width control on every screen is at least 44 dp tall`() {
        val files = listOf(
            File("src/main/java/care/ira/watch/ui/MainActivity.kt"),
            File("src/main/java/care/ira/watch/ui/WatchKeyboard.kt"),
            File("src/debug/java/care/ira/watch/testserver/TestServer.kt"),
        )
        val small = files.flatMap { f ->
            Regex("fillMaxWidth\\(\\)\\.height\\((\\d+)\\.dp\\)").findAll(f.readText())
                .map { it.groupValues[1].toInt() }.filter { it < 44 }.map { "${'$'}{f.name}: ${'$'}it dp" }.toList()
        }
        assertTrue("controls under 44 dp: ${'$'}small", small.isEmpty())
        // The rule has teeth: the files hold controls at all.
        assertTrue(files.all { Regex("fillMaxWidth\\(\\)\\.height\\(\\d+\\.dp\\)").containsMatchIn(it.readText()) })
    }

    /**
     * The text field (the pairing code, the test-server address) is a control too, and Compose gives it
     * no minimum touch size: at 11 sp with 8 dp of padding it was 42 dp (84 px at 320 dpi) on the
     * test-server screen in the emulator journey of 9 December 2026 (run 48204489053).
     */
    /**
     * Every control must have a place on the screen: the face column holds the two big buttons, Talk,
     * Unpair watch… and About, taller than a 454 px face, so it scrolls; and on the test-server screen
     * the line that says what Save did sits above the field, not below Back where a small face hides it
     * (the emulator journey of 9 December 2026, run 48217125002: About had empty bounds, the refusal
     * was never on screen).
     */
    @Test
    fun `the face scrolls and the test-server message is above the field`() {
        val home = source.substringAfter("fun HomeScreen(")
        val column = home.substring(home.indexOf("Column("), home.indexOf("verticalArrangement"))
        assertTrue(column.contains("verticalScroll(rememberScrollState())"))
        val testServer = File("src/debug/java/care/ira/watch/testserver/TestServer.kt").readText()
        val message = testServer.indexOf("Text(message,")
        assertTrue(message > 0 && message < testServer.indexOf("WatchTextField("))
    }

    @Test
    fun `the watch text field is at least 44 dp tall`() {
        val field = File("src/main/java/care/ira/watch/ui/WatchKeyboard.kt").readText().substringAfter("fun WatchTextField(")
        assertTrue(field.contains("heightIn(min = 44.dp)"))
    }
}
