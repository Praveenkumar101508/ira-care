package care.ira.watch.pairing

/**
 * One line under the pairing box saying why Pair is still grey, so typing never ends in a silent
 * screen (8 December 2026: a code changed by the keyboard left Pair grey with nothing said).
 * Empty when nothing is typed yet or the code has the right shape.
 */
object PairingHint {
    fun of(typed: String): String {
        val code = PairingStore.normalise(typed)
        if (code.isEmpty() || PairingStore.looksLikePairingCode(code)) return ""
        if (!code.startsWith("cp1", ignoreCase = true)) return "A code starts with cp1."
        val dots = code.count { it == '.' }
        if (dots < 2) return "Keep typing: a code has two dots. ${code.length} characters so far."
        if (dots > 2) return "A code has only two dots. Check it."
        return "Keep typing: the code is not finished. ${code.length} characters so far."
    }

    /**
     * A plain line for why a pairing try got no answer, from ApiOutcome.Offline's reason (an
     * exception's name or "server answered <code>"). The reason is kept, so a tester can quote it.
     */
    fun why(reason: String): String = when {
        reason == "server answered 429" -> "Too many tries. Wait a minute. (429)"
        reason.startsWith("server answered ") -> "The server had a problem. (" + reason.removePrefix("server answered ") + ")"
        reason.contains("UnknownHost") -> "The server's name was not found. Check the address. ($reason)"
        reason.contains("SSL") -> "A secure connection could not be made. ($reason)"
        reason.contains("Timeout") -> "The server took too long to answer. ($reason)"
        else -> "($reason)"
    }
}
