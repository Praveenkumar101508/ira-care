package care.ira.watch.pairing

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class PairingHintTest {
    @Test
    fun `nothing typed or a good code says nothing`() {
        assertEquals("", PairingHint.of(""))
        assertEquals("", PairingHint.of("Cp1. scope. ABCDEFGH"))
    }

    @Test
    fun `a code that is not there yet says why Pair is grey`() {
        assertEquals("A code starts with cp1.", PairingHint.of("hello"))
        assertTrue(PairingHint.of("cp1.abc").startsWith("Keep typing: a code has two dots."))
        assertEquals("A code has only two dots. Check it.", PairingHint.of("cp1.a.b.c"))
        assertTrue(PairingHint.of("cp1.scope.AB").startsWith("Keep typing: the code is not finished."))
    }
}
