package care.ira.probe

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.SystemClock

/**
 * Notes that the watch let the probe start after a reboot, and when. The activity compares it with
 * the time of the last boot: received after it means auto-start works on this watch. If the
 * background test is running, it is restarted, and the gap shows in its heartbeats.
 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val store = Store(context)
        val now = System.currentTimeMillis()
        store.putLong("boot_received_at", now)
        store.putLong("boot_received_uptime", SystemClock.elapsedRealtime())
        store.putString("boot_action", intent.action ?: "")
        if (store.survival != null) SurvivalService.start(context)
    }
}
