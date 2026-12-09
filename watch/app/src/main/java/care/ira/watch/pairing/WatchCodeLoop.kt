package care.ira.watch.pairing

import care.ira.watch.api.ApiOutcome
import care.ira.watch.api.WatchCode
import care.ira.watch.api.WatchCodeState
import kotlinx.coroutines.delay

/**
 * Pairing by the code the watch shows (server: care/watch_codes.py). The watch asks for a short
 * code, shows it, and checks every few seconds until someone in the family has typed it on the
 * dashboard; then it is handed an ordinary pairing code, which [run] returns for the usual pairing.
 * A code that expires is replaced by a new one; no answer from the server is said, and tried again.
 * Nobody types anything on the watch (8 December 2026: a 56-character code could not be typed on
 * a Galaxy Watch 4).
 */
class WatchCodeLoop(
    private val start: suspend () -> ApiOutcome<WatchCode>,
    private val check: suspend (String) -> ApiOutcome<WatchCodeState>,
    private val sleep: suspend (Long) -> Unit = { delay(it) },
) {
    sealed interface Shown {
        /** Asking the server for a code. */
        data object Asking : Shown
        /** The code to show, like K7P-4QX. */
        data class Code(val code: String) : Shown
        /** No code could be had; the line says why, and it is tried again shortly. */
        data class Trouble(val line: String) : Shown
    }

    /** Runs until a pairing code arrives and returns it; each change of what to show goes to [show]. */
    suspend fun run(show: (Shown) -> Unit): String {
        show(Shown.Asking)
        while (true) {
            when (val started = start()) {
                is ApiOutcome.Ok -> {
                    val code = started.value
                    show(Shown.Code(code.code))
                    val every = code.checkEveryS.coerceIn(MIN_CHECK_S, MAX_CHECK_S) * 1000L
                    var waited = 0L
                    while (waited < code.expiresIn * 1000L) {
                        sleep(every)
                        waited += every
                        when (val state = check(code.checkSecret)) {
                            is ApiOutcome.Ok -> {
                                val pairingCode = state.value.pairingCode
                                if (state.value.status == "ready" && pairingCode != null) return pairingCode
                            }
                            // Expired or unknown: stop checking and ask for a new code.
                            is ApiOutcome.Failed -> break
                            // A missed check: the code still stands, check again.
                            is ApiOutcome.Offline, is ApiOutcome.Unauthorised -> Unit
                        }
                    }
                }
                is ApiOutcome.Offline -> {
                    show(Shown.Trouble("No connection. Trying again. " + PairingHint.why(started.reason)))
                    sleep(RETRY_MS)
                }
                is ApiOutcome.Failed, is ApiOutcome.Unauthorised -> {
                    show(Shown.Trouble("No code from the server. Trying again."))
                    sleep(RETRY_MS)
                }
            }
        }
    }

    companion object {
        const val RETRY_MS = 10_000L
        const val MIN_CHECK_S = 2
        const val MAX_CHECK_S = 30
    }
}
