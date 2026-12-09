package care.ira.watch.voice

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.util.Log
import kotlinx.coroutines.Dispatchers
import java.util.concurrent.atomic.AtomicInteger

/** Something that listens for a short spoken answer. Returns null when nothing was heard. */
interface Listener {
    suspend fun listen(timeoutMs: Long): String?
    /** The answer, or why nothing was heard. `allowScreen`: Talk may fall back to the system's speak-now screen. */
    suspend fun hear(timeoutMs: Long, allowScreen: Boolean = false): Heard =
        listen(timeoutMs).let { if (it.isNullOrBlank()) Heard(null, NotHeard.SILENCE) else Heard.of(it) }
    fun shutdown() {}
}

/**
 * Android's own speech recogniser. Audio is never stored: only the text comes back. The rules
 * (main thread only, one at a time, always destroyed, late results ignored) are in
 * [RecognizerListener]; this only adapts the platform's recogniser to them.
 */
class AndroidListener(context: Context) :
    Listener by RecognizerListener(AndroidRecognizerFactory(context), Dispatchers.Main, SpeechScreenBridge(context))

/**
 * The recogniser's lifecycle, one line per event under the tag [TAG]: `available value=`, `create id=`,
 * `start id= offline=`, `ready id=`, `result id= chars=`, `error id= code=`, `cancel id=`, `destroy id=`, and the
 * listener's own decisions: `refused why=`, `again why=no_speech_yet`, `retry prefer_offline=false after=`, `fallback screen ...`,
 * `not_heard why=`. Read them on a real watch with `adb logcat -d -t 2000 -s IraListen`. Never
 * the words heard: a result is logged by its length only. The emulator journey reads these lines to
 * check, against a real recogniser, that each session is destroyed and that none overlaps (C-17.a).
 */
internal object ListenLog {
    const val TAG = "IraListen"
    private val ids = AtomicInteger()
    fun next(): Int = ids.incrementAndGet()
    fun line(msg: String) { Log.i(TAG, msg) }
}

class AndroidRecognizerFactory(private val context: Context) : RecognizerFactory {
    override fun microphoneAllowed(): Boolean =
        (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED)
            .also { ListenLog.line("microphone allowed=$it") }
    override fun log(line: String) = ListenLog.line(line)
    override fun available(): Boolean = SpeechRecognizer.isRecognitionAvailable(context).also { ListenLog.line("available value=$it") }
    override fun create(): Recognizer {
        val id = ListenLog.next()
        ListenLog.line("create id=$id")
        return AndroidRecognizer(SpeechRecognizer.createSpeechRecognizer(context), id)
    }
}

private class AndroidRecognizer(private val rec: SpeechRecognizer, private val id: Int) : Recognizer {
    override fun start(preferOffline: Boolean, onResult: (String?) -> Unit, onError: (Int) -> Unit) {
        // Named apart from the listener's own methods: inside the object, `onError(error)` would
        // call the object's onError again, forever.
        val deliverResult = onResult
        val deliverError = onError
        rec.setRecognitionListener(object : RecognitionListener {
            override fun onResults(results: Bundle?) {
                val heard = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                ListenLog.line("result id=$id chars=${heard?.length ?: 0}")
                deliverResult(heard)
            }
            override fun onError(error: Int) {
                ListenLog.line("error id=$id code=$error")
                deliverError(error)
            }
            override fun onReadyForSpeech(params: Bundle?) { ListenLog.line("ready id=$id") }
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onPartialResults(partialResults: Bundle?) {}
            override fun onEvent(eventType: Int, params: Bundle?) {}
        })
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, preferOffline)
            // Older speakers pause mid-sentence: wait longer before the turn ends (ListeningWindow).
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, ListeningWindow.COMPLETE_SILENCE_MS)
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, ListeningWindow.POSSIBLY_COMPLETE_SILENCE_MS)
        }
        ListenLog.line("start id=$id offline=$preferOffline")
        rec.startListening(intent)
    }

    override fun cancel() {
        ListenLog.line("cancel id=$id")
        rec.cancel()
    }

    override fun destroy() {
        rec.destroy()
        ListenLog.line("destroy id=$id")
    }
}
