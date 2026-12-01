package care.ira.watch.sensors.ppg

/**
 * Raw wrist PPG for IRA Care Heart's research pipeline (F3.d). Pure Kotlin: tested on the JVM.
 *
 * Standard Wear OS gives apps a finished heart rate, not the PPG signal, so on most watches there is
 * no source: [PpgCapability.NONE], and the app says so rather than guessing. A watch that does give
 * raw PPG (the IRA watch's own sensor HAL, E3.f; or a supported Samsung Galaxy Watch through Samsung's
 * Health Sensor SDK, which needs the owner's acceptance of its terms and is not built here) plugs in
 * behind [RawPpgSource]. Windows match the server estimator's input (care/heart_estimate.py): 8 s of
 * PPG with the wrist accelerometer, a 2 s step; and the same rejections (too short, not finite, flat,
 * saturated, motion data missing), so a bad window is dropped on the watch, never estimated.
 * Research only, and never an alarm: the server's heart estimate raises nothing (docs/ai/heart/MODEL_CARD.md).
 */
enum class PpgCapability { NONE, SIMULATED, REPLAY, VENDOR_SDK }

/** One timestamped PPG sample, and one timestamped accelerometer sample (g). */
data class PpgSample(val atMs: Long, val value: Float)
data class AccSample(val atMs: Long, val x: Float, val y: Float, val z: Float)

/** An 8 s window ready for the estimator: PPG at [ppgHz] and the accelerometer at [accHz], same span. */
data class PpgWindow(
    val startMs: Long,
    val ppgHz: Double,
    val ppg: FloatArray,
    val accHz: Double,
    val acc: Array<FloatArray>,
) {
    val seconds: Double get() = ppg.size / ppgHz
}

/** Why a window was not produced. */
enum class PpgReject { TOO_SHORT, GAP, NOT_FINITE, FLAT, SATURATED, NO_MOTION_DATA, RATE_OUT_OF_RANGE, NOT_MONOTONIC }

/** A source of raw PPG. [start] delivers samples as they arrive; a source without PPG never calls back. */
interface RawPpgSource {
    val capability: PpgCapability
    fun start(onPpg: (PpgSample) -> Unit, onAcc: (AccSample) -> Unit)
    fun stop()
}

/** The default on every watch that gives apps no raw PPG: says so, delivers nothing. */
object NoPpgSource : RawPpgSource {
    override val capability = PpgCapability.NONE
    override fun start(onPpg: (PpgSample) -> Unit, onAcc: (AccSample) -> Unit) {}
    override fun stop() {}
}

/** Recorded samples played back in order (tests, and replaying a recorded session for research). */
class ReplayPpgSource(private val ppg: List<PpgSample>, private val acc: List<AccSample>) : RawPpgSource {
    override val capability = PpgCapability.REPLAY
    @Volatile private var running = false
    override fun start(onPpg: (PpgSample) -> Unit, onAcc: (AccSample) -> Unit) {
        running = true
        var i = 0
        var j = 0
        while (running && (i < ppg.size || j < acc.size)) {
            if (j >= acc.size || (i < ppg.size && ppg[i].atMs <= acc[j].atMs)) onPpg(ppg[i++]) else onAcc(acc[j++])
        }
    }
    override fun stop() { running = false }
}

/**
 * Raw PPG leaves the provider only with the person's research consent (off by default): the gate
 * drops every sample while consent is off, and forgets what it buffered when consent is withdrawn.
 */
class PpgConsentGate(private val buffer: PpgWindowBuffer) {
    @Volatile var consented: Boolean = false
        set(value) {
            if (!value) buffer.clear()
            field = value
        }

    fun ppg(s: PpgSample) { if (consented) buffer.addPpg(s) }
    fun acc(s: AccSample) { if (consented) buffer.addAcc(s) }
}

/**
 * Turns samples into 8 s windows every 2 s. A window is produced only when the PPG covers it without a
 * gap longer than [maxGapMs], its rate is in range, every value is finite, it is not flat, at most 10 %
 * of it sits at the extremes (saturation), and the accelerometer covers the same span.
 */
class PpgWindowBuffer(
    private val windowMs: Long = 8_000,
    private val stepMs: Long = 2_000,
    private val maxGapMs: Long = 250,
    private val minHz: Double = 20.0,
    private val maxHz: Double = 256.0,
    private val onWindow: (PpgWindow) -> Unit,
    private val onReject: (PpgReject) -> Unit = {},
) {
    private val ppg = ArrayDeque<PpgSample>()
    private val acc = ArrayDeque<AccSample>()
    private var nextStartMs: Long? = null

    fun clear() {
        ppg.clear(); acc.clear(); nextStartMs = null
    }

    fun addAcc(s: AccSample) {
        if (acc.isNotEmpty() && s.atMs <= acc.last().atMs) return onReject(PpgReject.NOT_MONOTONIC)
        acc.addLast(s)
    }

    fun addPpg(s: PpgSample) {
        if (ppg.isNotEmpty() && s.atMs <= ppg.last().atMs) return onReject(PpgReject.NOT_MONOTONIC)
        ppg.addLast(s)
        if (nextStartMs == null) nextStartMs = s.atMs
        while (nextStartMs!! + windowMs <= s.atMs) {
            emit(nextStartMs!!)
            nextStartMs = nextStartMs!! + stepMs
            while (ppg.isNotEmpty() && ppg.first().atMs < nextStartMs!!) ppg.removeFirst()
            while (acc.isNotEmpty() && acc.first().atMs < nextStartMs!! - 1_000) acc.removeFirst()
        }
    }

    private fun emit(start: Long) {
        val end = start + windowMs
        val w = ppg.filter { it.atMs in start until end }
        if (w.size < 2) return onReject(PpgReject.TOO_SHORT)
        val span = w.last().atMs - w.first().atMs
        if (span < windowMs * 3 / 4) return onReject(PpgReject.TOO_SHORT)
        if (w.zipWithNext().any { (a, b) -> b.atMs - a.atMs > maxGapMs }) return onReject(PpgReject.GAP)
        val hz = (w.size - 1) * 1000.0 / span
        if (hz < minHz || hz > maxHz) return onReject(PpgReject.RATE_OUT_OF_RANGE)
        val values = FloatArray(w.size) { w[it].value }
        if (values.any { !it.isFinite() }) return onReject(PpgReject.NOT_FINITE)
        val lo = values.minOrNull()!!
        val hi = values.maxOrNull()!!
        if (hi - lo < 1e-6f) return onReject(PpgReject.FLAT)
        val atEdge = values.count { it <= lo || it >= hi }
        if (atEdge > values.size / 10) return onReject(PpgReject.SATURATED)
        val a = acc.filter { it.atMs in start until end }
        if (a.size < 2 || a.last().atMs - a.first().atMs < windowMs * 3 / 4) return onReject(PpgReject.NO_MOTION_DATA)
        if (a.any { !it.x.isFinite() || !it.y.isFinite() || !it.z.isFinite() }) return onReject(PpgReject.NOT_FINITE)
        val accHz = (a.size - 1) * 1000.0 / (a.last().atMs - a.first().atMs)
        onWindow(PpgWindow(start, hz, values, accHz,
            arrayOf(FloatArray(a.size) { a[it].x }, FloatArray(a.size) { a[it].y }, FloatArray(a.size) { a[it].z })))
    }
}
