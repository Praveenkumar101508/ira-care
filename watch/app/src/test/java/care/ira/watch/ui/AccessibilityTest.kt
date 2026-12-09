package care.ira.watch.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The watch has no instrumentation run here (no device), so the accessibility contract is checked
 * on the source. The rules (docs/design/UI.md, 3b): every control is a [BigButton] or the text field,
 * so it carries a description a screen reader says in full and is never shorter than
 * WatchTokens.Target; no text is smaller than WatchTokens.TextBody; no colour or size is named
 * outside WatchTokens; the main line is a live region; every screen scrolls. The emulator journey
 * then measures the drawn controls against its own floor (scripts/emulator/watch_smoke.py: every
 * home-screen button at least 44 dp tall, MIN_TARGET_DP). A real screen-reader pass on a watch is
 * still owed.
 */
class AccessibilityTest {
    private val ui = File("src/main/java/care/ira/watch/ui")
    private val main = File(ui, "MainActivity.kt").readText()
    private val tokens = File(ui, "WatchTokens.kt").readText()
    /** Every source that draws a screen: the main sources and the debug-only test-server screen. */
    private val screens = listOf(
        File(ui, "MainActivity.kt"), File(ui, "WatchKeyboard.kt"), File(ui, "WatchButtons.kt"),
        File("src/debug/java/care/ira/watch/testserver/TestServer.kt"),
    )

    private fun token(name: String, unit: String): Int =
        Regex("val $name = (\\d+)\\.$unit").find(tokens)?.groupValues?.get(1)?.toInt() ?: error("no token $name")

    @Test
    fun `the tokens keep the floors of 14 sp text and 44 dp targets`() {
        assertTrue(token("TextBody", "sp") >= 14)
        assertTrue(token("TextTitle", "sp") >= token("TextBody", "sp"))
        assertTrue(token("TextButton", "sp") >= token("TextBody", "sp"))
        assertTrue(token("Target", "dp") >= 44)
        assertTrue(token("BigTarget", "dp") >= token("Target", "dp"))
        assertTrue(token("FallOkTarget", "dp") >= token("BigTarget", "dp"))
    }

    @Test
    fun `every control on every screen is a BigButton or the text field, so it has a description and the full height`() {
        for (f in screens) {
            val src = f.readText()
            // Raw buttons only inside BigButton itself; everywhere else the shared one.
            val raw = Regex("(?<![A-Za-z])Button\\(").findAll(src).count()
            assertEquals("${f.name}: raw Button( calls", if (f.name == "WatchButtons.kt") 1 else 0, raw)
            // A BigButton call always names its description (a literal or the reminder choice's own).
            val calls = Regex("BigButton\\(").findAll(src).count()
            val described = Regex("description = (\"|choice\\.description|description[,)])").findAll(src).count()
            if (f.name != "WatchButtons.kt") assertTrue("${f.name}: calls=$calls described=$described", described >= calls)
            // No height literal under the target; heights are tokens or at least Target.
            val small = Regex("height(?:In)?\\((?:min = )?(\\d+)\\.dp\\)").findAll(src).map { it.groupValues[1].toInt() }.filter { it < 44 }.toList()
            assertTrue("${f.name}: heights under 44 dp: $small", small.isEmpty())
        }
        assertTrue("the home screen holds controls at all", Regex("BigButton\\(").findAll(main.substringAfter("fun HomeScreen(")).count() >= 3)
        assertTrue(File(ui, "WatchButtons.kt").readText().contains("fillMaxWidth().height(height)"))
        assertTrue(File(ui, "WatchKeyboard.kt").readText().contains("heightIn(min = WatchTokens.Target)"))
    }

    @Test
    fun `no text is smaller than the body size and no colour or size is named outside the tokens`() {
        for (f in screens) {
            val src = f.readText()
            val sizes = Regex("fontSize = (\\d+)\\.sp").findAll(src).map { it.groupValues[1].toInt() }.toList()
            assertTrue("${f.name}: font sizes named outside WatchTokens: $sizes", sizes.isEmpty())
            assertTrue("${f.name}: a colour named outside WatchTokens", !src.contains("Color(0x") && !src.contains("Color.Gray"))
        }
        // The tokens themselves: nothing under the floor is defined as a text size.
        val textSizes = Regex("val Text\\w+ = (\\d+)\\.sp").findAll(tokens).map { it.groupValues[1].toInt() }.toList()
        assertTrue("text sizes under the 14 sp floor: $textSizes", textSizes.isNotEmpty() && textSizes.all { it >= 14 })
    }

    @Test
    fun `the main line is announced as it changes and every screen scrolls`() {
        assertTrue(main.contains("liveRegion = LiveRegionMode.Assertive"))
        val watchScreen = main.substringAfter("fun WatchScreen(").substringBefore("}")
        assertTrue(watchScreen.contains("verticalScroll(rememberScrollState())"))
        // Every screen is a WatchScreen (or the About list, which scrolls by itself).
        for (name in listOf("PairingScreen", "UnpairScreen", "PermissionScreen")) {
            val screen = main.substringAfter("fun $name(").substringBefore("\n    }\n")
            assertTrue("$name scrolls", screen.contains("WatchScreen {"))
        }
        assertTrue(main.substringAfter("fun AboutScreen(").substringBefore("\n    }\n").contains("ScalingLazyColumn("))
        assertTrue(File("src/debug/java/care/ira/watch/testserver/TestServer.kt").readText().contains("WatchScreen {"))
    }

    /**
     * The test-server screen's message sits above the field, not below Back where a small face hides it
     * (the emulator journey of 9 December 2026, run 48217125002).
     */
    @Test
    fun `the test-server message is above the field`() {
        val testServer = File("src/debug/java/care/ira/watch/testserver/TestServer.kt").readText()
        val message = testServer.indexOf("Text(message,")
        assertTrue(message > 0 && message < testServer.indexOf("WatchTextField("))
    }

    /** The home screen shows at most three actions before anything happens; the rare ones sit below the fold. */
    @Test
    fun `the quiet face shows I'm OK, Help and Talk, and keeps Unpair and About below the fold`() {
        val face = main.substringAfter("private fun FaceScreen(").substringBefore("\n}\n")
        val labels = Regex("label = (\"[^\"]+\"|if \\(talking\\) \"Talking…\" else \"Talk to IRA\")").findAll(face).map { it.groupValues[1] }.toList()
        assertEquals(listOf("\"I'm OK\"", "\"Help\"", "if (talking) \"Talking…\" else \"Talk to IRA\"", "\"Unpair watch…\"", "\"About\""), labels)
        assertTrue(face.indexOf("Spacer(Modifier.height(WatchTokens.EndPadding))") in face.indexOf("Talk to IRA")..face.indexOf("Unpair watch"))
    }

    /**
     * Help is never below the fold. On a 1.2" face (about 227 dp across, 454 px at density 2 on the
     * wear emulator) a 72 sp countdown, a 36 sp clock and 64 dp buttons pushed Help off the fall, Help and
     * offline screens, and the emulator journey could not press it (PR #251). So: on each of these screens
     * nothing but the main line and the offline notice comes before I'm OK and Help, and the heights add up.
     */
    @Test
    fun `on the face, the fall countdown and a Help request, Help is on screen without scrolling`() {
        fun body(name: String) = main.substringAfter("private fun $name(").substringBefore("\n}\n")
        for (name in listOf("FaceScreen", "FallScreen", "SosScreen")) {
            val b = body(name)
            val help = b.indexOf("label = \"Help\"")
            assertTrue("$name has Help", help > 0)
            val before = b.substring(0, help)
            for (late in listOf("FaceClock.time", "SosWords.detail", "SosWords.since", "Text(activityLine", "TextCountdown")) {
                assertTrue("$name: $late is drawn before Help", !before.contains(late))
            }
        }
        // Budget in dp: top padding, a two-line main line (2 x 22), the offline line (20), the tallest I'm OK,
        // Help; it must end inside the 227 dp face.
        val top = token("EndPadding", "dp"); val gap = token("Gap", "dp")
        val end = top + 44 + 20 + gap + token("FallOkTarget", "dp") + gap + token("BigTarget", "dp")
        assertTrue("Help ends at $end dp on a 227 dp face", end <= 227)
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
