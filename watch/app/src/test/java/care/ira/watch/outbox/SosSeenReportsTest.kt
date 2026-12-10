package care.ira.watch.outbox

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SosSeenReportsTest {
    @Test
    fun `only the server's states are reported, each once per alert`() {
        val r = SosSeenReports()
        assertTrue(r.claim("a1", SosState.Received))
        assertFalse(r.claim("a1", SosState.Received))
        assertTrue(r.claim("a1", SosState.OnTheWay("Sravani")))
        assertFalse(r.claim("a1", SosState.OnTheWay("Uday")))
        assertTrue(r.claim("a2", SosState.Received))
        // The watch's own states are never reported: the server did not say them.
        assertFalse(r.claim("a1", SosState.Sending))
        assertFalse(r.claim("a1", SosState.WaitingForConnection))
        assertFalse(r.claim(null, SosState.Arrived("Sravani")))
    }

    @Test
    fun `a report that failed is tried again`() {
        val r = SosSeenReports()
        assertTrue(r.claim("a1", SosState.Arrived("Sravani")))
        r.release("a1", SosState.Arrived("Sravani"))
        assertTrue(r.claim("a1", SosState.Arrived("Sravani")))
    }

    @Test
    fun `server names match the server's states`() {
        assertEquals("received", SosState.Received.serverName())
        assertEquals("on_the_way", SosState.OnTheWay("x").serverName())
        assertEquals("arrived", SosState.Arrived("x").serverName())
        assertEquals("closed", SosState.Closed.serverName())
        assertNull(SosState.Idle.serverName())
        assertNull(SosState.Sending.serverName())
    }
}
