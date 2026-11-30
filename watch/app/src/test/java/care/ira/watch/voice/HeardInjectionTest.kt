package care.ira.watch.voice

import kotlinx.coroutines.async
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class HeardInjectionTest {
    @Test
    fun `words reach whoever collects them, trimmed`() = runBlocking {
        val got = async { HeardInjection.events.first() }
        yield()
        assertTrue(HeardInjection.inject("  I don't know  "))
        assertEquals("I don't know", got.await())
    }

    @Test
    fun `blank, missing and over-long words are refused`() {
        assertFalse(HeardInjection.inject(null))
        assertFalse(HeardInjection.inject("   "))
        assertFalse(HeardInjection.inject("a".repeat(HeardInjection.MAX_CHARS + 1)))
    }
}
