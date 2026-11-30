package care.ira.watch.voice

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.util.Locale
import kotlinx.coroutines.Dispatchers

/** Something that can say a sentence aloud. The real one wraps Android's TextToSpeech. */
interface Speaker {
    suspend fun speak(text: String, louder: Boolean)
    /** The person's pace (care/personal.py): 0.8 slow, 0.9 normal. */
    fun setRate(rate: Float) {}
    fun shutdown() {}
}

/**
 * Android's TextToSpeech. The rules (wait until ready, one sentence at a time, a time limit per
 * sentence, the volume put back after "louder") are in [EngineSpeaker]; this only adapts the
 * platform engine to them.
 */
class AndroidSpeaker(context: Context) : Speaker by EngineSpeaker(
    AndroidSpeechEngine(context), AndroidVolume(context.getSystemService(AudioManager::class.java)), Dispatchers.Main,
)

private class AndroidSpeechEngine(private val context: Context) : SpeechEngine {
    private var tts: TextToSpeech? = null
    private val waiting = mutableMapOf<String, (String) -> Unit>()

    override fun init(onReady: (Boolean) -> Unit) {
        tts = TextToSpeech(context) { status -> configure(status, onReady) }
    }

    private fun configure(status: Int, onReady: (Boolean) -> Unit) {
        val engine = tts
        if (status != TextToSpeech.SUCCESS || engine == null) {
            Log.i(TAG, "not ready status=$status")
            onReady(false)
        } else {
            engine.setAudioAttributes(
                AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
            )
            engine.language = Locale.UK
            Log.i(TAG, "ready engine=${engine.defaultEngine}")
            // One listener for the engine's life: each utterance finds its own waiter by id.
            engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) {}
                override fun onDone(utteranceId: String?) = finished(utteranceId, "done")
                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) = finished(utteranceId, "error")
                override fun onError(utteranceId: String?, errorCode: Int) = finished(utteranceId, "error")
                override fun onStop(utteranceId: String?, interrupted: Boolean) = finished(utteranceId, "stopped")
            })
            onReady(true)
        }
    }

    private fun finished(id: String?, how: String) {
        if (id == null) return
        Log.i(TAG, "end id=$id how=$how")
        synchronized(waiting) { waiting.remove(id) }?.invoke(id)
    }

    override fun setRate(rate: Float) { tts?.setSpeechRate(rate) }

    override fun speak(text: String, id: String, volume: Float, onDone: (String) -> Unit): Boolean {
        val engine = tts ?: return false
        synchronized(waiting) { waiting[id] = onDone }
        val params = Bundle().apply { putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, volume) }
        val ok = engine.speak(text, TextToSpeech.QUEUE_FLUSH, params, id) == TextToSpeech.SUCCESS
        // Lengths and ids only, never the words: the emulator journey checks one at a time and the
        // time limit from these lines (EngineSpeaker.limitFor).
        Log.i(TAG, "start id=$id chars=${text.length} limit_ms=${EngineSpeaker.limitFor(text)} volume=$volume accepted=$ok")
        if (!ok) synchronized(waiting) { waiting.remove(id) }
        return ok
    }

    override fun stop() {
        Log.i(TAG, "stop")
        tts?.stop()
    }

    override fun shutdown() {
        tts?.shutdown()
        tts = null
        synchronized(waiting) { waiting.clear() }
    }
}

private class AndroidVolume(private val audio: AudioManager) : VolumeControl {
    override fun current(): Int = audio.getStreamVolume(AudioManager.STREAM_MUSIC)
    override fun max(): Int = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
    override fun set(level: Int) {
        Log.i(TAG, "volume from=${current()} to=$level")
        audio.setStreamVolume(AudioManager.STREAM_MUSIC, level, 0)
    }
}

private const val TAG = "IraSpeech"
