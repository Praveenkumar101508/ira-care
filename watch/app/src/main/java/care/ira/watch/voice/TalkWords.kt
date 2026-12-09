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
