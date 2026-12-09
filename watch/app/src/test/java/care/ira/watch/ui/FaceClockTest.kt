package care.ira.watch.ui

import java.time.LocalDateTime
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class FaceClockTest {
    private val t = LocalDateTime.of(2026, 12, 9, 16, 5, 30, 250_000_000)

    @Test
    fun `the time follows the locale and the date has no year`() {
        assertEquals("16:05", FaceClock.time(t, Locale.UK))
        assertTrue(FaceClock.time(t, Locale.US).lowercase().replace(" ", " ").let { it == "4:05 pm" || it == "4:05 p.m." })
        assertEquals("Wed 9 Dec", FaceClock.date(t, Locale.UK))
        assertEquals("Wednesday 9 December, 16:05", FaceClock.spoken(t, Locale.UK))
    }

    @Test
    fun `the clock ticks on the minute`() {
        assertEquals(29_750L, FaceClock.millisToNextMinute(t))
        assertEquals(60_000L, FaceClock.millisToNextMinute(LocalDateTime.of(2026, 12, 9, 16, 5, 0, 0)))
    }
}
