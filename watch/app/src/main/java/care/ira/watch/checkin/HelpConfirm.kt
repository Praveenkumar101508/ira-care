package care.ira.watch.checkin

import care.ira.watch.core.Clock

/**
 * "Do you need help?" after the Help button (safety audit R10, D-169), as a state machine with no Android in it.
 *
 *   Idle ──Help tapped──▶ Asking ──Yes, a second tap, or the window ends with no answer──▶ Idle (Send)
 *                           │
 *                        No ("I'm fine") within the window
 *                           ▼
 *                         Idle (Cancelled: the server is told; no request for help is sent)
 *
 * The window is the person's setting (`help_confirm_s` from `/devices/me`, 10 s by default, 0 to 30).
 * Zero sends at once, exactly as the watch did before. The rule a frightened person depends on: NO ANSWER
 * SENDS. Silence, a dropped arm, a finger that never reaches Yes: the request still goes at the deadline.
 * Only an explicit No cancels, and that No is reported so the carers can see it.
 *
 * The press is written to disk ([PendingHelp]) while the question is open, so a process that dies in the
 * window still sends when it starts again ([recover]): even a crash is not an answer.
 *
 * A No in the first [NO_GUARD_MS] is ignored: the screen changes under a finger that may still be tapping
 * Help, and a frightened person's repeated tap must never land as "I'm fine".
 *
 * Only the button is questioned. Spoken "help" and a fall countdown's Help are already deliberate, and
 * the "Not OK" screen has already asked (the service sends those straight through).
 */
class HelpConfirm(private val clock: Clock, private val pending: PendingHelp? = null) {
    sealed class State {
        object Idle : State()
        data class Asking(val startedAt: Long, val windowMs: Long, val via: String) : State()
    }

    sealed class Action {
        object Vibrate : Action()
        data class Speak(val text: String) : Action()
        /** Write the Help request to the outbox now, `via` as the press came. */
        data class Send(val via: String) : Action()
        /** The person said No within the window: tell the server when, and with what window; send no Help. */
        data class Cancelled(val via: String, val windowS: Int, val atMillis: Long) : Action()
    }

    @Volatile
    var state: State = State.Idle
        private set

    val secondsLeft: Int?
        get() = (state as? State.Asking)?.let { s ->
            ((s.windowMs - (clock.nowMillis() - s.startedAt) + 999) / 1000).toInt().coerceAtLeast(0)
        }

    /** The Help button. With a window, the question; without one, or not from the button, the request at once. */
    @Synchronized
    fun helpPressed(via: String, confirmWindowS: Int): List<Action> {
        if (state is State.Asking) return send()   // a second tap is the clearest "yes" there is
        val window = windowS(confirmWindowS)
        if (window == 0 || via != VIA_BUTTON) return listOf(Action.Send(via))
        val now = clock.nowMillis()
        state = State.Asking(now, window * 1000L, via)
        pending?.mark(via, now)
        return listOf(Action.Vibrate, Action.Speak(question(window)))
    }

    @Synchronized
    fun yesPressed(): List<Action> = if (state is State.Asking) send() else emptyList()

    @Synchronized
    fun noPressed(): List<Action> {
        val s = state as? State.Asking ?: return emptyList()
        if (clock.nowMillis() - s.startedAt < NO_GUARD_MS) return emptyList()
        state = State.Idle
        pending?.clear()
        return listOf(Action.Cancelled(s.via, (s.windowMs / 1000).toInt(), clock.nowMillis()), Action.Speak(CANCELLED_LINE))
    }

    /** Time passed: at the deadline, with no answer, the request is sent. */
    @Synchronized
    fun tick(): List<Action> {
        val s = state as? State.Asking ?: return emptyList()
        if (clock.nowMillis() - s.startedAt < s.windowMs) return emptyList()
        return send()
    }

    /** At start: a press left on disk by a process that died in the window is sent now. */
    @Synchronized
    fun recover(): List<Action> {
        if (state is State.Asking) return emptyList()
        val via = pending?.take() ?: return emptyList()
        return listOf(Action.Send(via))
    }

    private fun send(): List<Action> {
        val s = state as? State.Asking ?: return emptyList()
        state = State.Idle
        pending?.clear()
        return listOf(Action.Send(s.via))
    }

    companion object {
        const val VIA_BUTTON = "button"
        const val MAX_WINDOW_S = 30
        /** A No this soon after the press is taken for a tap still meant for Help, and ignored. */
        const val NO_GUARD_MS = 1_500L
        const val CANCELLED_LINE = "OK. Nothing has been sent."
        fun windowS(setting: Int): Int = setting.coerceIn(0, MAX_WINDOW_S)
        /** The screen's line while the question is open; the seconds count down. */
        fun screenLine(secondsLeft: Int) = "Do you need help? Help is sent in $secondsLeft s."
        fun question(windowS: Int) =
            "Do you need help? Tap Yes to send help, or No if you are fine. If you do not answer, help is sent in $windowS seconds."
    }
}
