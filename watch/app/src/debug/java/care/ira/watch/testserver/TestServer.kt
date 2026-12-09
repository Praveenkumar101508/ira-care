package care.ira.watch.testserver

import android.content.Context
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import care.ira.watch.ui.BigButton
import care.ira.watch.ui.WatchScreen
import care.ira.watch.ui.WatchTokens
import androidx.compose.ui.text.style.TextAlign
import androidx.wear.compose.material.Text
import care.ira.watch.BuildConfig
import care.ira.watch.api.ServerAddress
import care.ira.watch.ui.KeyboardButton
import care.ira.watch.ui.WatchTextField
import care.ira.watch.ui.fieldValue

/**
 * Debug builds only: the care server's address for a test on a real watch, typed on the watch
 * before pairing and kept in the app's private preferences. A real watch cannot reach the
 * emulator's 10.0.2.2, so the stand-in device test (docs/evidence/device/GALAXY_WATCH4_TEST.md)
 * types the HTTPS address the "watch device test server (manual)" workflow prints.
 *
 * Only an address [ServerAddress.check] accepts is kept or used: https, or plain http to the
 * emulator's 10.0.2.2. A stored value that fails the check (edited by hand) is ignored and the
 * build's own address is used. The release source set has its own TestServer with no screen and
 * no storage: release always uses BuildConfig.CARE_API_BASE_URL (ReleaseServerAddressTest).
 */
object TestServer {
    const val EDITABLE = true
    private const val PREFS = "care_test_server"
    private const val KEY = "base_url"

    /** The address the watch talks to. */
    fun baseUrl(context: Context): String = resolve(stored(context), BuildConfig.CARE_API_BASE_URL)

    /** A stored address if it still passes the check, otherwise the build's own. */
    fun resolve(stored: String?, buildDefault: String): String =
        (stored?.let { ServerAddress.check(it) } as? ServerAddress.Check.Ok)?.url ?: buildDefault

    fun stored(context: Context): String? = prefs(context).getString(KEY, null)

    /** Keeps the address only when the check accepts it; returns the check either way. */
    fun save(context: Context, text: String): ServerAddress.Check {
        val check = ServerAddress.check(text)
        if (check is ServerAddress.Check.Ok) prefs(context).edit().putString(KEY, check.url).commit()
        return check
    }

    fun clear(context: Context) {
        prefs(context).edit().remove(KEY).commit()
    }

    /** The screen MainActivity shows from the pairing screen. Null in release builds. */
    val addressScreen: (@Composable (onDone: () -> Unit) -> Unit)? = { onDone -> TestServerScreen(onDone) }

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}

@Composable
private fun TestServerScreen(onDone: () -> Unit) {
    val context = LocalContext.current
    // A TextFieldValue, not a String: it keeps the keyboard's composing word (WatchFieldOptions).
    var text by remember { mutableStateOf(fieldValue(TestServer.stored(context) ?: "https://")) }
    var message by remember { mutableStateOf("Now: " + TestServer.baseUrl(context)) }
    // Scrolls, like every screen (WatchScreen); the end padding keeps Save off the round edge, where taps
    // missed it (8 December 2026, Galaxy Watch 4).
    WatchScreen {
        Text("Test server", fontSize = WatchTokens.TextTitle, textAlign = TextAlign.Center, modifier = Modifier.semantics { heading() })
        Spacer(Modifier.height(WatchTokens.Gap))
        Text("Test build only. Type the https:// address.", fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center)
        // The stored address, then what Save said: above the field, where a small face shows it. Below Back
        // it was off the bottom of a 454 px face, so a refused address looked like nothing happening
        // (the emulator journey of 9 December 2026, run 48217125002).
        Text(message, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Muted,
            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
        Spacer(Modifier.height(WatchTokens.Gap))
        val save: () -> Unit = {
            when (val check = TestServer.save(context, text.text)) {
                is ServerAddress.Check.Ok -> { message = "Saved."; onDone() }
                is ServerAddress.Check.Refused -> message = check.reason
            }
        }
        WatchTextField(
            value = text,
            onValueChange = { text = it },
            description = "Test server address",
            placeholder = "https://…",
            onDone = save,   // the keyboard's Done key saves too
        )
        Spacer(Modifier.height(WatchTokens.Gap))
        // A second way in: Wear OS's own input screen (WatchKeyboard).
        KeyboardButton(
            title = "Test server address",
            description = "Type the test server address on the watch keyboard",
            onText = { text = fieldValue(it) },
            onUnavailable = { message = "No keyboard on this watch. Use the box above." },
        )
        Spacer(Modifier.height(WatchTokens.Gap))
        BigButton(label = "Save", description = "Save the test server address", colour = WatchTokens.Ok, onClick = save)
        Spacer(Modifier.height(WatchTokens.Gap))
        BigButton(label = "Back", description = "Back to pairing. Nothing changes.", colour = WatchTokens.Grey, onClick = onDone)
    }
}
