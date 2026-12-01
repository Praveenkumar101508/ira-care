package care.ira.probe

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper

/**
 * The 8-hour background test: a foreground service, as the IRA CARE app uses, writing a heartbeat
 * every minute. If the watch's own power management stops it, the heartbeats show the gap. It stops
 * itself after 8 hours and 5 minutes.
 */
class SurvivalService : Service() {
    private val handler = Handler(Looper.getMainLooper())
    private val beat = object : Runnable {
        override fun run() {
            val store = Store(this@SurvivalService)
            val s = store.survival
            if (s == null) { stopSelf(); return }
            val next = s.beat(System.currentTimeMillis())
            store.survival = next
            if (next.hours >= ProbeLogic.BACKGROUND_HOURS + 5.0 / 60) { stopSelf(); return }
            handler.postDelayed(this, 60_000L)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL, "Background test", NotificationManager.IMPORTANCE_LOW))
        val n = Notification.Builder(this, CHANNEL)
            .setContentTitle("IRA sensor probe")
            .setContentText("Background test running")
            .setSmallIcon(android.R.drawable.ic_menu_info_details)
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) startForeground(ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        else startForeground(ID, n)
        handler.removeCallbacks(beat)
        handler.post(beat)
        return START_STICKY
    }

    override fun onDestroy() {
        handler.removeCallbacks(beat)
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL = "probe"
        private const val ID = 27
        fun start(context: Context) {
            context.startForegroundService(Intent(context, SurvivalService::class.java))
        }
    }
}
