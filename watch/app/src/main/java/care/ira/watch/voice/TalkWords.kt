package care.ira.watch.voice

/** What the watch says (and captions) when Talk heard nothing, one plain reason each (Task 3a). */
object TalkWords {
    fun notHeard(why: NotHeard): String = when (why) {
        NotHeard.NO_MICROPHONE -> "I can't use the microphone. Allow the microphone for IRA in the watch's settings."
        NotHeard.NO_RECOGNISER -> "Speech recognition isn't set up on this watch. Ask your family to check it."
        NotHeard.LANGUAGE -> "Speech recognition can't use English on this watch yet. Ask your family to download it."
        NotHeard.NETWORK -> "I couldn't reach speech recognition. Press Talk and try again."
        NotHeard.BUSY -> "The microphone is busy. Press Talk and try again in a moment."
        NotHeard.FAILED -> "Speech recognition stopped. Press Talk and try again."
        NotHeard.SILENCE, NotHeard.NONE -> "I didn't catch that. Press Talk and try again."
    }
}


/**
 * Talk's last failure, as the watch reports it to the server (G4, migration 126's closed list), so the
 * dashboard can say "Talk last failed at 16:05: microphone permission off". Pure Kotlin, tested on the JVM.
 */
object TalkFailure {
    fun code(why: NotHeard): String? = when (why) {
        NotHeard.NONE -> null
        NotHeard.NO_MICROPHONE -> "microphone_permission_off"
        NotHeard.SILENCE -> "no_speech"
        NotHeard.BUSY -> "recogniser_busy"
        NotHeard.NO_RECOGNISER, NotHeard.LANGUAGE -> "recogniser_unavailable"
        NotHeard.NETWORK -> "network"
        NotHeard.FAILED -> "other"
    }
}
