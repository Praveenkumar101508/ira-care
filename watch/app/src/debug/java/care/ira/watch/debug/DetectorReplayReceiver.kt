package care.ira.watch.debug

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.util.Log
import care.ira.watch.sensors.FallEvent
import care.ira.watch.sensors.FallInjection
import care.ira.watch.sensors.FallSettings
import care.ira.watch.sensors.TfLiteInference
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/**
 * Debug builds only: replays [DetectorReplay]'s synthetic traces through the watch's fall detection and model.
 *
 *   am broadcast -n care.ira.watch.debug/care.ira.watch.debug.DetectorReplayReceiver -a care.ira.watch.debug.REPLAY
 *
 * Writes Android/data/care.ira.watch.debug/files/ira_replay_<time>.json and logs it under IraReplay. With
 * `--ez countdown true` the first fall the detector raised (from the trace, not a made-up event) is handed to the
 * care service through [FallInjection], so the countdown, the voice question and the alert run from a real
 * detection of a synthetic trace. Nothing in the traces is a person; nothing personal is recorded.
 */
class DetectorReplayReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != ACTION) return
        val countdown = intent.getBooleanExtra(EXTRA_COUNTDOWN, false)
        val pending = goAsync()
        Thread {
            try {
                val loaded = TfLiteInference.load(context)
                val spec = loaded?.second ?: context.assets.open(TfLiteInference.SPEC_ASSET).use {
                    care.ira.watch.sensors.FallModelSpec.parse(it)
                }
                val iso = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.ROOT).apply { timeZone = TimeZone.getTimeZone("UTC") }
                val report = DetectorReplay.run(FallSettings(), spec, loaded?.first).copy(
                    device = mapOf("manufacturer" to Build.MANUFACTURER, "model" to Build.MODEL, "sdk" to Build.VERSION.SDK_INT.toString(),
                                   "soc" to if (Build.VERSION.SDK_INT >= 31) Build.SOC_MODEL else null),
                    writtenAt = iso.format(Date()),
                )
                val text = DeviceDiagnostics.json.encodeToString(ReplayReport.serializer(), report)
                val dir = context.getExternalFilesDir(null) ?: context.filesDir
                val file = File(dir, "ira_replay_${SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(Date())}.json")
                file.writeText(text)
                Log.i(TAG, "written ${file.absolutePath}: ${report.agreeWithExpected} of ${report.total} as expected")
                text.lineSequence().forEach { Log.i(TAG, it) }
                if (countdown) {
                    val first = report.traces.firstOrNull { it.fallRaised && it.fallExpected }
                    if (first != null) {
                        val ok = FallInjection.inject(FallEvent.SuspectedFall(System.currentTimeMillis(), first.peakG ?: 0.0,
                            if (first.raisedBy == "model") 0 else FallSettings().stillSeconds))
                        Log.i(TAG, "countdown from the replayed '${first.trace}': ${if (ok) "started" else "refused"}")
                    }
                }
            } catch (e: Exception) {
                Log.w(TAG, "replay failed: ${e.javaClass.simpleName}")
            } finally {
                pending.finish()
            }
        }.start()
    }

    companion object {
        const val TAG = "IraReplay"
        const val ACTION = "care.ira.watch.debug.REPLAY"
        const val EXTRA_COUNTDOWN = "countdown"
    }
}
