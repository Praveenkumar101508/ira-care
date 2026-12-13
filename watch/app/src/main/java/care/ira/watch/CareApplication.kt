package care.ira.watch

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager

class CareApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        // R1 (D-168): an uncaught exception is written down (when, its class) before the process ends, and the
        // next report carries it; the previous handler still runs, so Android restarts the sticky service as before.
        val recorder = care.ira.watch.core.CrashRecorder(java.io.File(filesDir, care.ira.watch.core.CrashRecorder.FILE_NAME))
        Thread.setDefaultUncaughtExceptionHandler(recorder.handler(Thread.getDefaultUncaughtExceptionHandler()))
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, getString(R.string.notification_channel), NotificationManager.IMPORTANCE_LOW),
        )
    }

    companion object {
        const val CHANNEL_ID = "ira_care"
    }
}
