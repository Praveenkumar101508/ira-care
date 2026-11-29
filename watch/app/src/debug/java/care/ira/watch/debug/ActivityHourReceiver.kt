package care.ira.watch.debug

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import care.ira.watch.service.CareDependencies
import care.ira.watch.service.CareForegroundService

/**
 * Debug builds only: close the activity estimate that is open now, for the emulator journey, where
 * waiting for the top of the hour would hold the run for up to an hour. The period runs from its
 * first window to now (shorter than an hour, never in the future, so the server's rules apply as
 * they are) and goes through the same consent rule as an hour that closes on time: kept and sent
 * only while the person's activity-sharing consent is granted. Then a sync is asked for.
 * `adb shell am broadcast -n <appId>/care.ira.watch.debug.ActivityHourReceiver -a care.ira.watch.debug.CLOSE_ACTIVITY_HOUR`
 * It exists in `src/debug` alone, so no release build has it.
 */
class ActivityHourReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != ACTION) return
        val sharing = CareDependencies.get(context).activitySharing
        sharing?.closeOpenNow(System.currentTimeMillis())
        Log.i(TAG, "activity hour closed now: sharing=${sharing?.sharing} discarded=${sharing?.discarded}")
        CareForegroundService.send(context, CareForegroundService.ACTION_SYNC)
    }

    companion object {
        const val TAG = "ActivityHour"
        const val ACTION = "care.ira.watch.debug.CLOSE_ACTIVITY_HOUR"
    }
}
