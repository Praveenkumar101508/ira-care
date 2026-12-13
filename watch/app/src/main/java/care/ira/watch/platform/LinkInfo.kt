package care.ira.watch.platform

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.telephony.TelephonyManager

/**
 * What the report says about the watch's link to the world (R17): which network carries its traffic
 * and whether a SIM is there. Closed words, so the server can keep a rule on them ("no cellular for
 * N minutes"); "unknown" whenever the platform will not say, never a guess. Pure mappings here, the
 * Android readers below.
 */
object NetworkKind {
    const val CELLULAR = "cellular"
    const val WIFI = "wifi"
    const val NONE = "none"
    const val UNKNOWN = "unknown"

    fun of(hasNetwork: Boolean, cellular: Boolean, wifi: Boolean): String = when {
        !hasNetwork -> NONE
        wifi -> WIFI
        cellular -> CELLULAR
        else -> UNKNOWN
    }

    fun unknown() = UNKNOWN
}

object SimStateWords {
    /** TelephonyManager's values, named here so the mapping is testable without Android. */
    const val SIM_STATE_UNKNOWN = 0
    const val SIM_STATE_ABSENT = 1
    const val SIM_STATE_READY = 5

    fun of(simState: Int?): String = when (simState) {
        SIM_STATE_READY -> "ready"
        SIM_STATE_ABSENT -> "absent"
        else -> "unknown"
    }
}

/** The Android readers. Every failure (no service, no permission) reads as "unknown". */
class AndroidLinkInfo(private val context: Context) {
    fun network(): String = runCatching {
        val cm = context.getSystemService(ConnectivityManager::class.java) ?: return NetworkKind.unknown()
        val active = cm.activeNetwork ?: return NetworkKind.NONE
        val caps = cm.getNetworkCapabilities(active) ?: return NetworkKind.unknown()
        NetworkKind.of(hasNetwork = true, cellular = caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR),
            wifi = caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI))
    }.getOrDefault(NetworkKind.unknown())

    fun simState(): String = runCatching {
        val tm = context.getSystemService(TelephonyManager::class.java) ?: return "unknown"
        SimStateWords.of(tm.simState)
    }.getOrDefault("unknown")
}
