package care.ira.watch.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Typing on a real watch goes through Wear OS's input screen (WatchKeyboard). These checks hold
 * the intent to the names androidx.wear:wear-input's RemoteInputIntentHelper uses, the cleaning of
 * what comes back, the plain Android build showing no button, and both typing screens offering
 * the button beside their text field (read from the source: there is no device here).
 */
class WatchKeyboardTest {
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
    fun `the pairing and test server screens offer the keyboard next to their field`() {
        val pairing = File("src/main/java/care/ira/watch/ui/MainActivity.kt").readText()
            .substringAfter("fun PairingScreen(").substringBefore("fun UnpairScreen(")
        val testServer = File("src/debug/java/care/ira/watch/testserver/TestServer.kt").readText()
            .substringAfter("fun TestServerScreen(")
        for ((name, screen) in listOf("pairing" to pairing, "test server" to testServer)) {
            assertTrue("$name: text field kept for adb input", screen.contains("BasicTextField("))
            assertTrue("$name: keyboard button", screen.contains("KeyboardButton("))
            assertTrue("$name: scrolls on a small face", screen.contains("verticalScroll(rememberScrollState())"))
        }
    }
}
