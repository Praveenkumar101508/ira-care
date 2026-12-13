package care.ira.watch.checkin

/**
 * Whether a check-in the server says is due has in fact been answered on this watch already.
 *
 * The server keeps offering a check-in until an answer arrives (`/devices/me/checkins/due` returns
 * asked and repeated ones too, so a question nobody answered is asked again). An answer goes to the
 * outbox first and is sent from there; if the next poll comes before it is delivered (a slow or
 * dropped connection, a back-off), the server still offers the same check-in. Asking it again put
 * the question the person had just answered back on the face, over "Thank you.", and asked it
 * aloud. The answer is not lost: the outbox delivers it, and the server closes the check-in then.
 *
 * Pure Kotlin, tested on the JVM. The paths are the outbox's own (CareApi.pathAnswer, pathMissed).
 */
object CheckinDue {
    fun answerPath(checkinId: String) = "/api/v1/care/devices/me/checkins/$checkinId/answer"
    fun missedPath(checkinId: String) = "/api/v1/care/devices/me/checkins/$checkinId/missed"

    /** True when the watch still holds this check-in's answer (or its "missed") for the server. */
    fun settledOnWatch(pendingPaths: Collection<String>, checkinId: String): Boolean =
        answerPath(checkinId) in pendingPaths || missedPath(checkinId) in pendingPaths
}
