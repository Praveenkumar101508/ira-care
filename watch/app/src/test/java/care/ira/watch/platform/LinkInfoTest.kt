package care.ira.watch.platform

import care.ira.watch.service.BatteryLevel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** R17: what the report says about the network, the SIM and charging, as plain closed words. */
class LinkInfoTest {
    @Test
    fun `the network is cellular, wifi, none or unknown`() {
        assertEquals("cellular", NetworkKind.of(hasNetwork = true, cellular = true, wifi = false))
        assertEquals("wifi", NetworkKind.of(hasNetwork = true, cellular = false, wifi = true))
        // Both transports: the watch is on Wi-Fi with 4G behind it; Wi-Fi is what carries the traffic.
        assertEquals("wifi", NetworkKind.of(hasNetwork = true, cellular = true, wifi = true))
        assertEquals("none", NetworkKind.of(hasNetwork = false, cellular = false, wifi = false))
        assertEquals("unknown", NetworkKind.of(hasNetwork = true, cellular = false, wifi = false))
        assertEquals("unknown", NetworkKind.unknown())
    }

    @Test
    fun `the SIM state is ready, absent or unknown, and no permission is unknown`() {
        assertEquals("ready", SimStateWords.of(SimStateWords.SIM_STATE_READY))
        assertEquals("absent", SimStateWords.of(SimStateWords.SIM_STATE_ABSENT))
        assertEquals("unknown", SimStateWords.of(SimStateWords.SIM_STATE_UNKNOWN))
        assertEquals("unknown", SimStateWords.of(null))
        assertEquals("unknown", SimStateWords.of(3))   // PIN required: the SIM is there but not usable; not claimed as ready
    }

    @Test
    fun `charging comes from the battery broadcast's plugged value`() {
        assertNull(BatteryLevel.charging(null))
        assertEquals(false, BatteryLevel.charging(0))
        assertEquals(true, BatteryLevel.charging(1))
        assertEquals(true, BatteryLevel.charging(4))
    }
}
