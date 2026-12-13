package care.ira.watch.checkin

import care.ira.watch.core.Clock

/**
 * "Do you need help?" after the Help button (R10, D-159), as a state machine with no Android in it.
 *
 *   Idle ──Help tapped──▶ Asking ──"Yes, send help", a second tap, or the window ends──▶ Idle (Send)
 *                           │
 *                        "No, I'm fine" within the window
 *                           ▼
 *                         Idle (Cancelled: the server is told, nothing else is sent)
 *
 * The window is the person's setting (`help_confirm_s`, 10 s by default, 0 to 30). Zero means the
 * tap sends at once, exactly as the watch did before. The rule a frightened person depends on: NO
 * ANSWER SENDS. Silence, a dropped watch, a finger that never reaches Yes: the request still goes
 * at the deadline. Only an explicit No cancels, and that No is reported so the carers can see it.
 *
 * A Help press during the monthly SOS test (`via` "sos_test") is never questioned: the watch has just
 * asked the person to press it. Nor is a fall countdown's Help: FallCountdown owns that screen.
 */
class HelpConfirm(private val clock: Clock) {
    sealed class State {
        object Idle : State()
        data class Asking(val startedAt: Long, val windowMs: Long, val via: String) : State()
    }

    sealed class Action {
        object Vibrate : Action()
        data class Speak(val text: String) : Action()
        /** Write the Help request to the outbox now, `via` as the press came. */
        data class Send(val via: String) : Action()
        /** The person said no within the window: tell the server, send no Help. */
        data class Cancelled(val via: String, val windowS: Int) : Action()
    }

    @Volatile
    var state: State = State.Idle
        private set

    val secondsLeft: Int?
        get() = (state as? State.Asking)?.let { s ->
            ((s.windowMs - (clock.nowMillis() - s.startedAt) + 999) / 1000).toInt().coerceAtLeast(0)
        }

    /** The Help button. With a window, the question; without one (or during the test), the request at once. */
    @Synchronized
    fun helpPressed(via: String, confirmWindowS: Int): List<Action> {
        if (state is State.Asking) {
            // A second tap is the clearest "yes" there is.
            state = State.Idle
            return listOf(Action.Send(via))
        }
        val window = windowS(confirmWindowS)
        if (window == 0 || via != "button") return listOf(Action.Send(via))
        state = State.Asking(clock.nowMillis(), window * 1000L, via)
        return listOf(Action.Vibrate, Action.Speak(question(window)))
    }

    @Synchronized
    fun yesPressed(): List<Action> {
        val s = state as? State.Asking ?: return emptyList()
        state = State.Idle
        return listOf(Action.Send(s.via))
    }

    @Synchronized
    fun noPressed(): List<Action> {
        val s = state as? State.Asking ?: return emptyList()
        state = State.Idle
        return listOf(Action.Cancelled(s.via, (s.windowMs / 1000).toInt()), Action.Speak(CANCELLED_LINE))
    }

    /** Time passed: at the deadline, with no answer, the request is sent. */
    @Synchronized
    fun tick(): List<Action> {
        val s = state as? State.Asking ?: return emptyList()
        if (clock.nowMillis() - s.startedAt < s.windowMs) return emptyList()
        state = State.Idle
        return listOf(Action.Send(s.via))
    }

    companion object {
        const val MAX_WINDOW_S = 30
        const val CANCELLED_LINE = "OK. Nothing has been sent."
        fun windowS(setting: Int): Int = setting.coerceIn(0, MAX_WINDOW_S)
        fun question(windowS: Int) =
            "Do you need help? Tap Yes to send help, or No if you are fine. If you do not answer, help is sent in $windowS seconds."
    }
}
