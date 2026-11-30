package care.ira.watch.debug

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import care.ira.watch.storage.StorageFaults

/**
 * Debug builds only: turn the storage fault on or off for the emulator journey (C-19.c).
 * `adb shell am broadcast -n <appId>/care.ira.watch.debug.StorageFaultReceiver -a care.ira.watch.debug.STORAGE_FAULT --ez on true`
 * It exists in `src/debug` alone, so no release build has it.
 */
class StorageFaultReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != ACTION) return
        StorageFaults.failSealing = intent.getBooleanExtra("on", false)
        Log.i(TAG, "storage fault ${if (StorageFaults.failSealing) "on" else "off"}")
    }

    companion object {
        const val TAG = "StorageFault"
        const val ACTION = "care.ira.watch.debug.STORAGE_FAULT"
    }
}
