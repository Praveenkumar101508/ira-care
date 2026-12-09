package care.ira.watch.voice

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.speech.RecognizerIntent
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull
import java.lang.ref.WeakReference

/**
 * The last resort for Talk: the system's own "speak now" screen (RecognizerIntent.ACTION_RECOGNIZE_SPEECH),
 * used only when the watch has no recogniser of its own or neither try could use the language (Task 3a, D-138).
 * The watch app is on screen when Talk is pressed, so the screen may be opened from here. The words come back
 * through [SpeechScreenActivity]; audio is never stored by the watch.
 */
class SpeechScreenBridge(private val context: Context) : SpeechScreen {
    override fun available(): Boolean =
        context.packageManager.queryIntentActivities(SpeechScreenActivity.request(), 0).isNotEmpty()
            .also { ListenLog.line("fallback screen available=$it") }

    override suspend fun recognise(timeoutMs: Long): String? {
        val answer = CompletableDeferred<String?>()
        SpeechScreenActivity.pending = answer
        return try {
            context.startActivity(Intent(context, SpeechScreenActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            withTimeoutOrNull(timeoutMs) { answer.await() }
        } catch (e: RuntimeException) {
            ListenLog.line("fallback screen error=${e.javaClass.simpleName}")
            null
        } finally {
            SpeechScreenActivity.pending = null
            SpeechScreenActivity.close()
        }
    }
}

/** Opens the system's speak-now screen, hands its first result to the waiting Talk turn, and closes. */
class SpeechScreenActivity : ComponentActivity() {
    companion object {
        @Volatile internal var pending: CompletableDeferred<String?>? = null
        @Volatile private var open: WeakReference<Activity>? = null
        fun request(): Intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            .putExtra(RecognizerIntent.EXTRA_PROMPT, "Talk to IRA")
        internal fun close() { open?.get()?.finish(); open = null }
    }

    private val launcher = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val heard = if (result.resultCode == Activity.RESULT_OK)
            result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() else null
        pending?.complete(heard)
        finish()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        open = WeakReference(this)
        if (savedInstanceState == null) {
            try {
                launcher.launch(request())
            } catch (e: RuntimeException) {
                ListenLog.line("fallback screen error=${e.javaClass.simpleName}")
                pending?.complete(null)
                finish()
            }
        }
    }

    override fun onDestroy() {
        if (open?.get() === this) open = null
        super.onDestroy()
    }
}
