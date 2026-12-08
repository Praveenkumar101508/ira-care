package care.ira.watch.ui

import android.app.RemoteInput
import android.content.ActivityNotFoundException
import android.content.Intent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.wear.compose.material.Button
import androidx.wear.compose.material.ButtonDefaults
import androidx.wear.compose.material.Text
import care.ira.watch.BuildConfig

/**
 * Typing on a real watch.
 *
 * A Compose text field does not take the watch keyboard reliably on Wear OS. On Galaxy watches
 * with the Samsung keyboard, the letters typed stayed in the keyboard's suggestion strip and never
 * reached the field (a Galaxy Watch6 in Samsung Remote Test Lab and a Galaxy Watch 4, 8 December
 * 2026). Wear OS's own way to ask for text is its input screen (keyboard, handwriting or voice),
 * started with the remote-input intent; it hands the text back to the app when the wearer
 * confirms. The action and extras below are the ones androidx.wear:wear-input's
 * RemoteInputIntentHelper puts on that intent, used here directly so the app takes on no new
 * library.
 *
 * The text field stays next to the button: `adb shell input text` (the emulator journey, and a
 * phone with Bugjaeger on a real watch) types into it, and the plain Android build, which has no
 * input screen, keeps using it with its own keyboard.
 */
object WatchKeyboard {
    const val ACTION_REMOTE_INPUT = "android.support.wearable.input.action.REMOTE_INPUT"
    const val EXTRA_REMOTE_INPUTS = "android.support.wearable.input.extra.REMOTE_INPUTS"
    const val EXTRA_TITLE = "android.support.wearable.input.extra.TITLE"
    const val RESULT_KEY = "care.ira.watch.typed_text"

    /** Only the Wear OS build has the system input screen; the plain Android build has none. */
    fun offered(platform: String = BuildConfig.PLATFORM): Boolean = platform == "wearos"

    /** The intent that opens the watch's input screen, headed with [title]. */
    fun intent(title: String): Intent {
        val input = RemoteInput.Builder(RESULT_KEY).setLabel(title).setAllowFreeFormInput(true).build()
        return Intent(ACTION_REMOTE_INPUT)
            .putExtra(EXTRA_REMOTE_INPUTS, arrayOf(input))
            .putExtra(EXTRA_TITLE, title)
    }

    /** The text the input screen returned, or null when the wearer backed out without any. */
    fun result(data: Intent?): String? =
        cleaned(data?.let { RemoteInput.getResultsFromIntent(it) }?.getCharSequence(RESULT_KEY))

    /** Keyboards and dictation leave stray spaces and line breaks around the text that was meant. */
    fun cleaned(text: CharSequence?): String? = text?.toString()?.trim()?.takeIf { it.isNotEmpty() }
}

/**
 * The button that opens the watch's input screen and puts what was typed into [onText]. Nothing
 * is shown on the plain Android build. [onUnavailable] runs if no input screen answers the intent.
 */
@Composable
fun KeyboardButton(
    title: String,
    description: String,
    onText: (String) -> Unit,
    onUnavailable: () -> Unit = {},
) {
    if (!WatchKeyboard.offered()) return
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        WatchKeyboard.result(result.data)?.let(onText)
    }
    Button(
        onClick = {
            try {
                launcher.launch(WatchKeyboard.intent(title))
            } catch (e: ActivityNotFoundException) {
                onUnavailable()
            }
        },
        colors = ButtonDefaults.secondaryButtonColors(),
        modifier = Modifier.fillMaxWidth().height(44.dp).semantics { contentDescription = description },
    ) { Text("Keyboard", fontSize = 13.sp) }
}
