package care.ira.watch.health

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.samsung.android.service.health.tracking.ConnectionListener
import com.samsung.android.service.health.tracking.HealthTracker
import com.samsung.android.service.health.tracking.HealthTrackerException
import com.samsung.android.service.health.tracking.HealthTrackingService
import com.samsung.android.service.health.tracking.data.DataPoint
import com.samsung.android.service.health.tracking.data.HealthTrackerType
import com.samsung.android.service.health.tracking.data.ValueKey
import java.time.Instant

/**
 * Blood oxygen through the Samsung Health Sensor SDK (only in a build made with the SDK's AAR:
 * `-PIRA_SAMSUNG_HEALTH_SDK_AAR=/path/to/samsung-health-sensor-api.aar`). Without Samsung's partner
 * approval it works only with Health Platform developer mode on (docs/security/SAMSUNG_HEALTH_SENSOR_SDK.md).
 *
 * This file is compiled only in that build, so CI does not compile it; the SDK names here follow
 * Samsung's published guide (as read on 11 December 2026 from search digests, not from the pages
 * themselves) and have NOT been compiled against the AAR. See docs/security/SAMSUNG_SDK_STATUS.md.
 */
object Spo2Meters {
    fun create(context: Context): Spo2Meter = SamsungSpo2Meter(context.applicationContext)
}

private class SamsungSpo2Meter(private val context: Context) : Spo2Meter {
    private val main = Handler(Looper.getMainLooper())
    private var service: HealthTrackingService? = null
    private var tracker: HealthTracker? = null
    private var pending: ((Spo2Result) -> Unit)? = null

    override val available: Boolean = true

    override fun measure(onResult: (Spo2Result) -> Unit) {
        cancel()
        pending = onResult
        main.postDelayed({ finish(Spo2Result.TryAgain("timeout")) }, BloodOxygen.TIMEOUT_MS)
        val listener = object : ConnectionListener {
            override fun onConnectionSuccess() {
                try {
                    val s = service ?: return finish(Spo2Result.NotAvailable)
                    val types = s.trackingCapability.supportHealthTrackerTypes
                    if (!types.contains(HealthTrackerType.SPO2_ON_DEMAND)) return finish(Spo2Result.NotAvailable)
                    val t = s.getHealthTracker(HealthTrackerType.SPO2_ON_DEMAND)
                    tracker = t
                    t.setEventListener(object : HealthTracker.TrackerEventListener {
                        override fun onDataReceived(points: List<DataPoint>) {
                            for (p in points) {
                                val status = p.getValue(ValueKey.SpO2Set.STATUS)
                                val percent = p.getValue(ValueKey.SpO2Set.SPO2)
                                BloodOxygen.fromStatus(status, percent, Instant.now())?.let { finish(it); return }
                            }
                        }
                        override fun onFlushCompleted() {}
                        override fun onError(error: HealthTracker.TrackerError) {
                            Log.i(TAG, "spo2 tracker_error=$error")
                            finish(if (isPermanent(error.name)) Spo2Result.NotAvailable else Spo2Result.TryAgain("error"))
                        }
                    })
                } catch (e: RuntimeException) {
                    Log.i(TAG, "spo2 start_failed=${e.javaClass.simpleName}")
                    finish(Spo2Result.TryAgain("error"))
                }
            }
            override fun onConnectionEnded() {}
            override fun onConnectionFailed(e: HealthTrackerException) {
                // Health Platform missing, too old, or developer mode off without partner approval.
                Log.i(TAG, "spo2 connection_failed code=${e.errorCode}")
                finish(Spo2Result.NotAvailable)
            }
        }
        try {
            service = HealthTrackingService(listener, context).also { it.connectService() }
        } catch (e: RuntimeException) {
            finish(Spo2Result.NotAvailable)
        }
    }

    private fun finish(result: Spo2Result) {
        val cb = pending ?: return
        pending = null
        release()
        main.post { cb(result) }
    }

    override fun cancel() {
        pending = null
        release()
    }

    private fun release() {
        main.removeCallbacksAndMessages(null)
        runCatching { tracker?.unsetEventListener() }
        runCatching { service?.disconnectService() }
        tracker = null
        service = null
    }

    private companion object {
        const val TAG = "IraSpo2"

        /** Errors that retrying cannot fix: the permission is missing, or Samsung's policy refuses this package and
         *  signing certificate (SDK_POLICY_ERROR: not registered, partner approval or developer mode missing).
         *  Compared by name so a constant the AAR does not have cannot break the build. */
        fun isPermanent(name: String) = name == "PERMISSION_ERROR" || name == "SDK_POLICY_ERROR"
    }
}
