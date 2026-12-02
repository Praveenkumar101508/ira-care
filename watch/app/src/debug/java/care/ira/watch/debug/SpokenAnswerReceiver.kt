package care.ira.watch.debug

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import care.ira.watch.voice.HeardInjection

/**
 * Debug builds only: words spoken during a fall countdown or to an open check-in, for the emulator
 * journey, whose microphone carries no speech. `adb shell am broadcast -n <appId>/care.ira.watch.debug.SpokenAnswerReceiver
 * -a care.ira.watch.debug.SPOKEN_ANSWER --es text "I don't know"` hands the words to the care
 * service through [HeardInjection], which treats them as the recogniser's result (FallCountdown.heard
 * during a countdown, CheckinController.answered with "voice" while a check-in is open). Exported so the
 * shell can reach it; it exists in `src/debug` alone, so no release build has it (tests/readiness/test_watch_synthetic_fall.py).
 */
class SpokenAnswerReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != ACTION) return
        val text = intent.getStringExtra(EXTRA_TEXT)
        val accepted = HeardInjection.inject(text)
        // The length only: the journey knows what it sent.
        Log.i(TAG, "spoken answer ${if (accepted) "injected" else "refused"} chars=${text?.length ?: 0}")
    }

    companion object {
        const val TAG = "SpokenAnswer"
        const val ACTION = "care.ira.watch.debug.SPOKEN_ANSWER"
        const val EXTRA_TEXT = "text"
    }
}
