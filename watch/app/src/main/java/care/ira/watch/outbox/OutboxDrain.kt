package care.ira.watch.outbox

import care.ira.watch.api.ApiOutcome

/**
 * One pass over the outbox: every due event in order, until one cannot be sent now. One pass at a
 * time per outbox. The Help handler, the sync loop and the periodic worker all drain; two passes
 * that read the outbox at once both saw a Help that had just failed as due and sent it again before
 * its back-off (Wear emulator run 46220864383: a second attempt 3.7 s after a 503, where the
 * outbox waits 5 s). Holding the outbox's own lock, a later pass reads it after the earlier pass
 * has recorded the failure and its back-off. Pure Kotlin: tested on the JVM.
 */
object OutboxDrain {
    interface Handler {
        fun send(event: UrgentEvent): ApiOutcome<String>
        fun delivered(event: UrgentEvent, body: String) {}
        fun refused(event: UrgentEvent, status: Int) {}
        fun waiting(event: UrgentEvent) {}
        fun unauthorised() {}
    }

    /** True when everything due was answered; false when the pass stopped (offline, 5xx, 401). */
    fun pass(outbox: Outbox, handler: Handler): Boolean = synchronized(outbox) {
        for (event in outbox.due()) {
            when (val out = handler.send(event)) {
                is ApiOutcome.Ok -> { outbox.complete(event.idempotencyKey); handler.delivered(event, out.value) }
                is ApiOutcome.Failed -> { outbox.complete(event.idempotencyKey); handler.refused(event, out.status) }
                is ApiOutcome.Offline -> { outbox.failed(event.idempotencyKey, out.reason); handler.waiting(event); return false }
                is ApiOutcome.Unauthorised -> { handler.unauthorised(); return false }
            }
        }
        true
    }
}
