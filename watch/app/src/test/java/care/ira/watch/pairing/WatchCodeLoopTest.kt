package care.ira.watch.pairing

import care.ira.watch.api.ApiOutcome
import care.ira.watch.api.WatchCode
import care.ira.watch.api.WatchCodeState
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class WatchCodeLoopTest {
    private fun code(c: String, expiresIn: Int = 600) = ApiOutcome.Ok(WatchCode(c, "secret-$c", expiresIn, 3))
    private val waiting = ApiOutcome.Ok(WatchCodeState("waiting", expiresIn = 500))
    private fun ready(p: String) = ApiOutcome.Ok(WatchCodeState("ready", pairingCode = p))

    @Test
    fun `the code is shown and the pairing code is returned once it has been typed`() = runBlocking {
        val checks = ArrayDeque(listOf<ApiOutcome<WatchCodeState>>(waiting, ApiOutcome.Offline("ConnectException"), waiting, ready("cp1.scope.ABCDEFGH")))
        val shown = mutableListOf<WatchCodeLoop.Shown>()
        val secrets = mutableListOf<String>()
        val slept = mutableListOf<Long>()
        val out = WatchCodeLoop({ code("K7P-4QX") }, { secrets += it; checks.removeFirst() }, { slept += it }).run { shown += it }
        assertEquals("cp1.scope.ABCDEFGH", out)
        assertEquals(listOf(WatchCodeLoop.Shown.Asking, WatchCodeLoop.Shown.Code("K7P-4QX")), shown)
        assertEquals(List(4) { "secret-K7P-4QX" }, secrets)
        assertEquals(List(4) { 3000L }, slept)
    }

    @Test
    fun `an expired code is replaced by a new one`() = runBlocking {
        val codes = ArrayDeque(listOf(code("AAA-AAA", expiresIn = 6), code("BBB-BBB")))
        val checks = ArrayDeque(listOf<ApiOutcome<WatchCodeState>>(waiting, waiting, ready("cp1.scope.ABCDEFGH")))
        val shown = mutableListOf<WatchCodeLoop.Shown>()
        val out = WatchCodeLoop({ codes.removeFirst() }, { checks.removeFirst() }, { }).run { shown += it }
        assertEquals("cp1.scope.ABCDEFGH", out)
        assertEquals(WatchCodeLoop.Shown.Code("BBB-BBB"), shown.last())
    }

    @Test
    fun `a code the server no longer knows is replaced at once`() = runBlocking {
        val codes = ArrayDeque(listOf(code("AAA-AAA"), code("BBB-BBB")))
        val checks = ArrayDeque(listOf<ApiOutcome<WatchCodeState>>(ApiOutcome.Failed(404, "expired"), ready("cp1.scope.ABCDEFGH")))
        val out = WatchCodeLoop({ codes.removeFirst() }, { checks.removeFirst() }, { }).run { }
        assertEquals("cp1.scope.ABCDEFGH", out)
        assertTrue(codes.isEmpty())
    }

    @Test
    fun `no answer when asking for a code is said, and tried again`() = runBlocking {
        val starts = ArrayDeque(listOf<ApiOutcome<WatchCode>>(ApiOutcome.Offline("server answered 429"), code("K7P-4QX")))
        val shown = mutableListOf<WatchCodeLoop.Shown>()
        val slept = mutableListOf<Long>()
        val out = WatchCodeLoop({ starts.removeFirst() }, { ready("cp1.scope.ABCDEFGH") }, { slept += it }).run { shown += it }
        assertEquals("cp1.scope.ABCDEFGH", out)
        val trouble = shown.filterIsInstance<WatchCodeLoop.Shown.Trouble>().single()
        assertTrue(trouble.line, trouble.line.contains("429"))
        assertEquals(WatchCodeLoop.RETRY_MS, slept.first())
    }
}
