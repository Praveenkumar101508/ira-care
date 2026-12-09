package care.ira.watch.ui

import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Typing on a real watch (WatchKeyboard): the fields keep the keyboard's composing word and ask
 * for letter-by-letter entry, the Keyboard button's intent uses the names Wear OS's input screen
 * answers to, what comes back is cleaned, the plain Android build shows no button, and both typing
 * screens use the shared field and the button (read from the source: there is no device here).
 */
class WatchKeyboardTest {
    @Test
    fun `the fields ask the keyboard for letter-by-letter entry with no suggestions`() {
        assertEquals(KeyboardType.Password, WatchFieldOptions.keyboardType)
        assertEquals(false, WatchFieldOptions.autoCorrectEnabled)
        assertEquals(ImeAction.Done, WatchFieldOptions.imeAction)
    }

    @Test
    fun `text that arrives at once puts the cursor at its end`() {
        val v = fieldValue("https://example.test")
        assertEquals("https://example.test", v.text)
        assertEquals(TextRange(20), v.selection)
    }

    @Test
    fun `the intent uses the names Wear OS's input screen answers to`() {
        assertEquals("android.support.wearable.input.action.REMOTE_INPUT", WatchKeyboard.ACTION_REMOTE_INPUT)
        assertEquals("android.support.wearable.input.extra.REMOTE_INPUTS", WatchKeyboard.EXTRA_REMOTE_INPUTS)
        assertEquals("android.support.wearable.input.extra.TITLE", WatchKeyboard.EXTRA_TITLE)
    }

    @Test
    fun `what the input screen returns is trimmed, and nothing typed is no text`() {
        assertEquals("cp1.scope.ABCDEFGH", WatchKeyboard.cleaned("  cp1.scope.ABCDEFGH\n"))
        assertEquals("https://example.test", WatchKeyboard.cleaned("https://example.test "))
        assertNull(WatchKeyboard.cleaned("   "))
        assertNull(WatchKeyboard.cleaned(""))
        assertNull(WatchKeyboard.cleaned(null))
    }

    @Test
    fun `only the Wear OS build offers the input screen`() {
        assertTrue(WatchKeyboard.offered("wearos"))
        assertFalse(WatchKeyboard.offered("aosp"))
    }

    @Test
    fun `the pairing and test server screens use the shared field and the keyboard button`() {
        val pairing = File("src/main/java/care/ira/watch/ui/MainActivity.kt").readText()
            .substringAfter("fun PairingScreen(").substringBefore("fun UnpairScreen(")
        val testServer = File("src/debug/java/care/ira/watch/testserver/TestServer.kt").readText()
            .substringAfter("fun TestServerScreen(")
        for ((name, screen) in listOf("pairing" to pairing, "test server" to testServer)) {
            assertTrue("$name: shared field", screen.contains("WatchTextField("))
            assertFalse("$name: no String-driven field of its own", screen.contains("BasicTextField("))
            assertTrue("$name: field value, not String", screen.contains("TextFieldValue") || screen.contains("fieldValue("))
            assertTrue("$name: keyboard button", screen.contains("KeyboardButton("))
            // WatchScreen (MainActivity) is the shared scrolling column; AccessibilityTest checks it scrolls.
            assertTrue("$name: scrolls on a small face", screen.contains("WatchScreen {") || screen.contains("verticalScroll(rememberScrollState())"))
        }
    }
}
