package care.ira.watch.outbox

import java.time.ZoneId
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SosWordsTest {
    @Test
    fun `the detail line says what happens next and never more than the server said`() {
        assertEquals("Sending to your family and carers…", SosWords.detail(SosState.Sending))
        assertEquals("Your family and carers are being told.", SosWords.detail(SosState.Received))
        assertEquals("Stay where you are if you can.", SosWords.detail(SosState.OnTheWay("Sravani")))
        assertNull(SosWords.detail(SosState.Arrived("Sravani")))
        assertNull(SosWords.detail(SosState.Closed))
        assertNull(SosWords.detail(SosState.Idle))
        // Waiting for a connection never claims anyone has been told.
        assertFalse(SosWords.detail(SosState.WaitingForConnection)!!.contains("told"))
    }

    @Test
    fun `the since line is the time Help was sent in the watch's zone`() {
        val t = java.time.LocalDateTime.of(2026, 12, 9, 16, 5).atZone(ZoneId.of("Europe/London")).toInstant().toEpochMilli()
        assertEquals("Help sent at 16:05", SosWords.since(t, ZoneId.of("Europe/London")))
        assertNull(SosWords.since(null))
    }

    @Test
    fun `the wrist vibrates gently once when the news changes and never for its own steps`() {
        assertTrue(SosWords.vibrates(SosState.Received, SosState.OnTheWay("Sravani")))
        assertTrue(SosWords.vibrates(SosState.OnTheWay("Sravani"), SosState.Arrived("Sravani")))
        assertTrue(SosWords.vibrates(SosState.Arrived("Sravani"), SosState.Closed))
        assertFalse(SosWords.vibrates(SosState.OnTheWay("Sravani"), SosState.OnTheWay("Sravani")))
        assertFalse(SosWords.vibrates(SosState.Idle, SosState.Sending))
        assertFalse(SosWords.vibrates(SosState.Sending, SosState.Received))
        assertFalse(SosWords.vibrates(SosState.Closed, SosState.Idle))
    }
}
