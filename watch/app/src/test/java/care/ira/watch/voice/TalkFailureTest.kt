package care.ira.watch.voice

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class TalkFailureTest {
    @Test
    fun `every reason maps to the server's closed list`() {
        val allowed = setOf("microphone_permission_off", "no_speech", "recogniser_busy", "recogniser_unavailable", "network", "other")
        for (why in NotHeard.values()) {
            val code = TalkFailure.code(why)
            if (why == NotHeard.NONE) assertNull(code) else assertEquals(true, code in allowed)
        }
        assertEquals("microphone_permission_off", TalkFailure.code(NotHeard.NO_MICROPHONE))
        assertEquals("no_speech", TalkFailure.code(NotHeard.SILENCE))
    }
}
