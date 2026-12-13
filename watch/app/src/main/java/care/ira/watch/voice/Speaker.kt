package care.ira.watch.voice

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.os.Handler
import android.os.Looper
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.util.Locale
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob

/** Something that can say a sentence aloud. The real one wraps Android's TextToSpeech. */
interface Speaker {
    suspend fun speak(text: String, louder: Boolean)
    /** The person's pace (care/personal.py): 0.8 slow, 0.9 normal. */
    fun setRate(rate: Float) {}
    /** The person's volume for ordinary lines (care/personal.py VOLUME_RANGE, R30): help and fall lines ignore it. */
    fun setVolume(volume: Float) {}
    fun shutdown() {}
}

/**
 * Android's TextToSpeech. The rules (wait until ready, one sentence at a time, a time limit per
 * sentence, the volume put back after "louder") are in [EngineSpeaker]; this only adapts the
 * platform engine to them.
 */
class AndroidSpeaker(context: Context, voiceSource: VoiceSource? = null) : Speaker by EngineSpeaker(
    engineFor(context, voiceSource), AndroidVolume(context.getSystemService(AudioManager::class.java)), Dispatchers.Main,
)

/** IRA's own voice from the server when there is a source (D-141), the watch's own voice otherwise. */
private fun engineFor(context: Context, source: VoiceSource?): SpeechEngine {
    val own = AndroidSpeechEngine(context)
    if (source == null) return own
    return HybridSpeechEngine(
        own, source, AudioTrackPlayer(),
        CoroutineScope(SupervisorJob() + Dispatchers.Main), Dispatchers.IO, Dispatchers.Main,
        log = { Log.i(TAG, it) },
    )
}

/**
 * The best voice the watch's engine has for British English, then any English: installed on the watch
 * (no network needed), the highest quality, and a neural or "high" voice where the engine offers one.
 * Samsung's engine on Galaxy watches lists several; the default is not always the best.
 */
internal object VoicePick {
    data class Candidate(val name: String, val language: String, val country: String, val quality: Int,
                         val needsNetwork: Boolean, val notInstalled: Boolean)

    fun best(voices: List<Candidate>): Candidate? = voices
        .filter { it.language == "en" && !it.needsNetwork && !it.notInstalled }
        .maxWithOrNull(compareBy<Candidate>({ it.country == "GB" }, { it.quality }, { it.name.contains("neural", ignoreCase = true) }))
}

/** Plays IRA's voice as the assistant's speech, at the sentence's volume. */
private class AudioTrackPlayer : PcmPlayer {
    private var track: AudioTrack? = null
    private val handler = Handler(Looper.getMainLooper())

    override fun play(pcm: Pcm, volume: Float, onDone: () -> Unit) {
        stop()
        val t = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setSampleRate(pcm.sampleRate).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setTransferMode(AudioTrack.MODE_STATIC)
            .setBufferSizeInBytes(pcm.samples.size * 2)
            .build()
        track = t
        t.write(pcm.samples, 0, pcm.samples.size)
        t.setVolume(volume)
        t.setNotificationMarkerPosition(pcm.samples.size)
        var finished = false
        val done = { if (!finished) { finished = true; onDone() } }
        t.setPlaybackPositionUpdateListener(object : AudioTrack.OnPlaybackPositionUpdateListener {
            override fun onMarkerReached(track: AudioTrack?) = done()
            override fun onPeriodicNotification(track: AudioTrack?) {}
        }, handler)
        // The marker is not reached on every device: the line's own length, with a margin, also ends it.
        handler.postDelayed({ if (track === t) done() }, pcm.durationMs + 300)
        t.play()
    }

    override fun stop() {
        track?.let { runCatching { it.stop() }; it.release() }
        track = null
    }
}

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
            pickBestVoice(engine)
            Log.i(TAG, "ready engine=${engine.defaultEngine} voice=${engine.voice?.name}")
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

    private fun pickBestVoice(engine: TextToSpeech) {
        val voices = runCatching { engine.voices?.toList() }.getOrNull().orEmpty()
        val best = VoicePick.best(voices.map {
            VoicePick.Candidate(it.name, it.locale.language, it.locale.country, it.quality, it.isNetworkConnectionRequired,
                it.features?.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) == true)
        }) ?: return
        voices.firstOrNull { it.name == best.name }?.let { engine.voice = it }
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
