package care.ira.watch.outbox

/**
 * What the wrist says about a Help request or a fall, and nothing more than
 * the truth:
 *
 *   Sending            the event is in the outbox, an attempt is under way
 *   WaitingForConnection  the server could not be reached; the outbox retries
 *   Received           the server confirmed it has the request ("Help request received")
 *   OnTheWay(name)     a responder said "I'm on my way"
 *   Arrived(name)      that responder has arrived
 *   Closed             the alert was resolved
 *
 * [Received], [OnTheWay], [Arrived] and [Closed] can only come from the server
 * (`/devices/me/sos` or its stream). The watch never says help is coming on
 * its own.
 */
sealed class SosState {
    object Idle : SosState()
    object Sending : SosState()
    object WaitingForConnection : SosState()
    object Received : SosState()
    data class OnTheWay(val name: String) : SosState()
    data class Arrived(val name: String) : SosState()
    object Closed : SosState()

    /** The words on the screen (and spoken). */
    fun text(): String? = when (this) {
        Idle -> null
        Sending -> "Sending…"
        WaitingForConnection -> "Waiting for connection. Help request saved."
        Received -> "Help request received."
        is OnTheWay -> "$name is on the way."
        is Arrived -> "$name has arrived."
        Closed -> "This is now resolved."
    }

    /** The server's name for a state it reported, for "seen on the watch" (G1); null for the watch's own states. */
    fun serverName(): String? = when (this) {
        Received -> "received"
        is OnTheWay -> "on_the_way"
        is Arrived -> "arrived"
        Closed -> "closed"
        else -> null
    }

    companion object {
        /** From the server's `{state, responder_name}`; unknown states read as Received, never as help coming. */
        fun fromServer(state: String?, responderName: String?): SosState? = when (state) {
            null, "idle" -> null
            "asking" -> null
            "received" -> Received
            "on_the_way" -> OnTheWay(responderName ?: "Someone")
            "arrived" -> Arrived(responderName ?: "Someone")
            "closed" -> Closed
            else -> Received
        }
    }
}


/**
 * What the wrist says about a carer's visit, from the server only (109):
 * "Sravani is coming at 10:00", "Sravani is here". A late visit reads the
 * same as an expected one to the person: the lateness is the coordinator's
 * problem, not theirs to worry about.
 */
sealed class VisitState {
    object None : VisitState()
    data class Expected(val name: String, val time: String?) : VisitState()
    data class Here(val name: String) : VisitState()

    fun text(): String? = when (this) {
        None -> null
        is Expected -> if (time != null) "$name is coming at $time." else "$name is coming today."
        is Here -> "$name is here."
    }

    companion object {
        /** From the server's `{state, carer_name, planned_start}`; unknown states read as nothing. */
        fun fromServer(state: String?, carerName: String?, plannedStart: String?): VisitState = when (state) {
            "expected", "late" -> Expected(carerName ?: "Your carer", localTime(plannedStart))
            "here" -> Here(carerName ?: "Your carer")
            else -> None
        }

        /** "2026-11-23T10:00:00+00:00" -> "10:00" in the watch's own zone; null when unreadable. */
        fun localTime(iso: String?): String? = iso?.let {
            runCatching {
                val t = java.time.OffsetDateTime.parse(it).atZoneSameInstant(java.time.ZoneId.systemDefault())
                "%02d:%02d".format(t.hour, t.minute)
            }.getOrNull()
        }
    }
}

/**
 * What the watch says when "I'm OK" is pressed with no question open (8 December 2026, Galaxy
 * Watch 4: the press did nothing at all, which looked broken). A help request is not cancelled
 * from the wrist: the person is told that help is still coming and a carer closes it.
 */
object OkWithoutQuestion {
    fun line(sos: SosState): String = when (sos) {
        SosState.Sending, SosState.WaitingForConnection, SosState.Received, is SosState.OnTheWay, is SosState.Arrived ->
            "Thank you. Help is still coming; your carer will close it when they reach you."
        else -> "Thank you. There is nothing to answer right now."
    }
}



/**
 * The SOS screen's second line and its vibration (3b): who, when and what happens next, from the state
 * the server reported and nothing more. Pure Kotlin, tested on the JVM.
 */
object SosWords {
    /** The line under the main line, or null when the main line says it all. */
    fun detail(state: SosState): String? = when (state) {
        SosState.Idle, SosState.Closed, is SosState.Arrived -> null
        SosState.Sending -> "Sending to your family and carers…"
        SosState.WaitingForConnection -> "It is sent as soon as the watch is connected."
        SosState.Received -> "Your family and carers are being told."
        is SosState.OnTheWay -> "Stay where you are if you can."
    }

    /** "Help sent at 16:05", from when the request opened; null while nothing is open. */
    fun since(sinceMillis: Long?, zone: java.time.ZoneId = java.time.ZoneId.systemDefault()): String? = sinceMillis?.let {
        val t = java.time.Instant.ofEpochMilli(it).atZone(zone)
        "Help sent at %02d:%02d".format(t.hour, t.minute)
    }

    /**
     * A gentle vibration when the news changes: someone is on the way, has arrived, or closed it. Not for
     * the watch's own steps (sending, waiting, received), which the person just caused, and never twice
     * for the same state.
     */
    fun vibrates(from: SosState, to: SosState): Boolean =
        from != to && (to is SosState.OnTheWay || to is SosState.Arrived || to == SosState.Closed)
}


/**
 * Seen on the watch (G1): the face drew a state the server reported, and the server is told once per
 * alert and state, so the dashboard can say "Seen on the watch 16:07". A report that could not be sent
 * is tried again the next time the face draws that state. Pure Kotlin, tested on the JVM.
 */
class SosSeenReports {
    private val sent = mutableSetOf<String>()

    /** True when this (alert, state) has not been reported yet; it is then counted as reported. */
    @Synchronized
    fun claim(alertId: String?, state: SosState): Boolean {
        val name = state.serverName() ?: return false
        if (alertId.isNullOrBlank()) return false
        return sent.add("$alertId/$name")
    }

    /** The report failed: let the next drawing try again. */
    @Synchronized
    fun release(alertId: String, state: SosState) {
        state.serverName()?.let { sent.remove("$alertId/$it") }
    }
}
