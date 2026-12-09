package care.ira.watch.voice

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.CoroutineDispatcher

/**
 * IRA's own voice (Task E, D-141): the care server speaks IRA's line with Kokoro and the watch plays it.
 * The watch's own voice is used instead whenever it matters:
 *  - help and fall lines (EngineSpeaker's `louder`): always the watch's own voice, no network in the way;
 *  - no answer from the server within [FETCH_BUDGET_MS], an error, or audio the watch cannot read.
 * Pure Kotlin apart from [VoiceSource] and [PcmPlayer], so the choices are tested on the JVM.
 */
object IraVoice {
    /** How long the watch waits for the server's audio before it says the line itself. */
    const val FETCH_BUDGET_MS = 2_500L
    /** The watch's pace (0.8 slow, 0.9 normal; care/personal.py) as the server's speed (1.0 normal). */
    fun speedFor(rate: Float): Float = (rate / 0.9f).coerceIn(0.7f, 1.3f)
}

/** Where IRA's voice comes from: the server's audio for a line, or null (not now, not set up, too slow). */
fun interface VoiceSource {
    fun fetch(text: String, speed: Float, timeoutMs: Long): ByteArray?
}

/** 16-bit mono PCM out of a WAV, or null when it is not one the watch can play. */
data class Pcm(val sampleRate: Int, val samples: ShortArray) {
    val durationMs: Long get() = samples.size * 1000L / sampleRate

    companion object {
        fun fromWav(bytes: ByteArray): Pcm? {
            if (bytes.size < 44) return null
            val b = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
            if (String(bytes, 0, 4, Charsets.US_ASCII) != "RIFF" || String(bytes, 8, 4, Charsets.US_ASCII) != "WAVE") return null
            var pos = 12
            var rate = 0
            var channels = 0
            var bits = 0
            while (pos + 8 <= bytes.size) {
                val id = String(bytes, pos, 4, Charsets.US_ASCII)
                val size = b.getInt(pos + 4)
                val body = pos + 8
                if (size < 0 || body + size > bytes.size) return null
                when (id) {
                    "fmt " -> {
                        if (b.getShort(body).toInt() != 1) return null // PCM only
                        channels = b.getShort(body + 2).toInt()
                        rate = b.getInt(body + 4)
                        bits = b.getShort(body + 14).toInt()
                    }
                    "data" -> {
                        if (channels != 1 || bits != 16 || rate <= 0) return null
                        val out = ShortArray(size / 2)
                        b.position(body)
                        b.asShortBuffer().get(out, 0, out.size)
                        return if (out.isEmpty()) null else Pcm(rate, out)
                    }
                }
                pos = body + size + (size and 1)
            }
            return null
        }
    }
}

/** Plays PCM at a volume; `onDone` once it has finished or was stopped. */
interface PcmPlayer {
    fun play(pcm: Pcm, volume: Float, onDone: () -> Unit)
    fun stop()
}

/**
 * The server's voice first, the watch's own [local] engine otherwise. The rules of one sentence at a time,
 * the time limit and the volume stay in [EngineSpeaker], which drives this like any other engine.
 */
class HybridSpeechEngine(
    private val local: SpeechEngine,
    private val source: VoiceSource,
    private val player: PcmPlayer,
    private val scope: CoroutineScope,
    private val io: CoroutineDispatcher,
    private val main: CoroutineDispatcher,
    private val log: (String) -> Unit = {},
    private val now: () -> Long = System::currentTimeMillis,
) : SpeechEngine {
    private var rate = 0.9f
    private var job: Job? = null

    override fun init(onReady: (Boolean) -> Unit) = local.init(onReady)

    override fun setRate(rate: Float) {
        this.rate = rate
        local.setRate(rate)
    }

    override fun speak(text: String, id: String, volume: Float, onDone: (String) -> Unit): Boolean =
        speak(text, id, volume, onDone, ownVoice = false)

    override fun speak(text: String, id: String, volume: Float, onDone: (String) -> Unit, ownVoice: Boolean): Boolean {
        if (ownVoice) {
            log("voice source=watch why=help_or_fall chars=${text.length}")
            return local.speak(text, id, volume, onDone)
        }
        val started = now()
        job = scope.launch(main) {
            val audio = withContext(io) { runCatching { source.fetch(text, IraVoice.speedFor(rate), IraVoice.FETCH_BUDGET_MS) }.getOrNull() }
            val pcm = audio?.let { Pcm.fromWav(it) }
            if (pcm != null) {
                log("voice source=server first_sound_ms=${now() - started} chars=${text.length} audio_ms=${pcm.durationMs}")
                player.play(pcm, volume) { onDone(id) }
            } else {
                log("voice source=watch why=${if (audio == null) "no_server_audio" else "unreadable_audio"} after_ms=${now() - started} chars=${text.length}")
                if (!local.speak(text, id, volume, onDone)) onDone(id)
            }
        }
        return true
    }

    override fun stop() {
        job?.cancel()
        player.stop()
        local.stop()
    }

    override fun shutdown() {
        job?.cancel()
        player.stop()
        local.shutdown()
    }
}
