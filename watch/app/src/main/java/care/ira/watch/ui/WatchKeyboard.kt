package care.ira.watch.ui

import android.app.RemoteInput
import android.content.ActivityNotFoundException
import android.content.Intent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.TextUnit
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
 * The text field ([WatchTextField]) stays next to the button and is typed into directly as well:
 * `adb shell input text` (the emulator journey, and a phone with Bugjaeger on a real watch) uses
 * it, and the plain Android build, which has no input screen, keeps using it with its keyboard.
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
 * How the typing screens' text fields ask the keyboard to behave.
 *
 * The Samsung keyboard builds each word in its suggestion strip and hands it to the field as a
 * "composing" word. A Compose field driven by a plain String loses that composing word on every
 * recomposition, so only the first letter arrived and the rest stayed in the strip (8 December
 * 2026, Galaxy Watch6 and Galaxy Watch 4). Two things fix it, and both are used:
 * - the fields hold a TextFieldValue, which carries the composing range across recompositions;
 * - the keyboard is asked for a password-style entry, which Samsung's keyboard types letter by
 *   letter with no suggestion strip and no learning. A pairing code is a one-time secret that
 *   no keyboard should learn either; the text stays visible because no visual transformation
 *   hides it.
 */
val WatchFieldOptions = KeyboardOptions(
    capitalization = KeyboardCapitalization.None,
    autoCorrectEnabled = false,
    keyboardType = KeyboardType.Password,
    imeAction = ImeAction.Done,
)

/**
 * The text field of the typing screens: visible on a black face (an outlined box, a white
 * cursor, and [placeholder] while it is empty), typed into with [WatchFieldOptions], and [onDone]
 * when the keyboard's Done key is pressed. `adb shell input text` still types into it.
 */
@Composable
fun WatchTextField(
    value: TextFieldValue,
    onValueChange: (TextFieldValue) -> Unit,
    description: String,
    placeholder: String,
    onDone: () -> Unit = {},
    fontSize: TextUnit = 12.sp,
) {
    BasicTextField(
        value = value,
        onValueChange = onValueChange,
        singleLine = true,
        keyboardOptions = WatchFieldOptions,
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        textStyle = TextStyle(color = Color.White, fontSize = fontSize),
        cursorBrush = SolidColor(Color.White),
        // At least 44 dp tall, like every control (AccessibilityTest): at 11 sp with 8 dp of padding the box
        // was 42 dp, under the emulator journey's minimum (run 48204489053, the test-server screen).
        modifier = Modifier.fillMaxWidth().heightIn(min = 44.dp).semantics { contentDescription = description },
        decorationBox = { inner ->
            Box(
                Modifier.fillMaxWidth().heightIn(min = 44.dp)
                    .border(1.dp, Color.Gray, RoundedCornerShape(10.dp))
                    .padding(horizontal = 8.dp, vertical = 8.dp),
                contentAlignment = Alignment.CenterStart,
            ) {
                if (value.text.isEmpty()) Text(placeholder, color = Color.Gray, fontSize = fontSize)
                inner()
            }
        },
    )
}

/** [text] as a field value with the cursor at its end, for text that arrives all at once. */
fun fieldValue(text: String): TextFieldValue = TextFieldValue(text, TextRange(text.length))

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
