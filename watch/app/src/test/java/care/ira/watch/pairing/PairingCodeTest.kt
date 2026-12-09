package care.ira.watch.pairing

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PairingCodeTest {
    @Test
    fun `a pairing code has three parts and the right prefix`() {
        assertTrue(PairingStore.looksLikePairingCode("cp1.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA.ABCDEFGH"))
        assertTrue(PairingStore.looksLikePairingCode("  cp1.scope.ABCDEFGH  "))
        assertFalse(PairingStore.looksLikePairingCode("cd1.scope.secret"))   // a device token, not a code
        assertFalse(PairingStore.looksLikePairingCode("cp1.scope"))
        assertFalse(PairingStore.looksLikePairingCode("cp1..ABCDEFGH"))
        assertFalse(PairingStore.looksLikePairingCode("cp1.scope.AB"))
        assertFalse(PairingStore.looksLikePairingCode(""))
    }

    @Test
    fun `what keyboards add is taken out, and the secret keeps its case`() {
        // A capital first letter and a space after each dot, as Galaxy keyboards type it.
        assertEquals("cp1.Ab_c-D.XyZ12345", PairingStore.normalise("Cp1. Ab_c-D. XyZ12345 "))
        assertEquals("cp1.scope.ABCDEFGH", PairingStore.normalise("CP1.scope.ABCD\nEFGH"))
        assertTrue(PairingStore.looksLikePairingCode("Cp1. scope. ABCDEFGH"))
        assertEquals("cd1.scope.secret", PairingStore.normalise("cd1.scope.secret"))
        assertFalse(PairingStore.looksLikePairingCode("Cd1. scope. secret1"))
    }
}
