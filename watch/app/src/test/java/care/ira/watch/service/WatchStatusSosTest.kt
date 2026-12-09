package care.ira.watch.service

import care.ira.watch.outbox.SosState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class WatchStatusSosTest {
    @Test
    fun `the moment Help opened is kept through the states and cleared at idle`() {
        var s = WatchStatus(paired = true, permissionGranted = true)
        s = s.withSos(SosState.Sending, 1_000L)
        assertEquals(1_000L, s.sosSinceMillis)
        s = s.withSos(SosState.Received, 5_000L)
        assertEquals(1_000L, s.sosSinceMillis)
        s = s.withSos(SosState.OnTheWay("Sravani"), 9_000L)
        assertEquals(SosState.OnTheWay("Sravani"), s.sos)
        assertEquals(1_000L, s.sosSinceMillis)
        s = s.withSos(SosState.Idle, 20_000L)
        assertNull(s.sosSinceMillis)
        assertEquals(SosState.Idle, s.sos)
    }
}
