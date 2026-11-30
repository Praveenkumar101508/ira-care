package care.ira.watch.outbox

import care.ira.watch.checkin.FakeClock
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class OutboxTest {
    private val clock = FakeClock(1_000_000)
    private fun tmp() = File.createTempFile("outbox", ".jsonl").also { it.delete() }

    @Test
    fun `an event is on disk before anything is sent and survives a restart`() {
        val file = tmp()
        val box = Outbox(file, clock)
        val e = box.enqueue(Outbox.KIND_HELP, "/api/v1/care/devices/me/help", """{"via":"button"}""")
        assertTrue(file.exists() && file.readText().contains(e.idempotencyKey))
        // A new process opens the same file: the event is still there, same key.
        val reopened = Outbox(file, clock)
        assertEquals(listOf(e), reopened.pending())
        assertEquals(e.idempotencyKey, reopened.due().single().idempotencyKey)
    }

    @Test
    fun `completing removes only that event and keeps the order of the rest`() {
        val box = Outbox(tmp(), clock)
        val a = box.enqueue(Outbox.KIND_FALL_STARTED, "/fall", "{}")
        clock.advance(1)
        val b = box.enqueue(Outbox.KIND_ANSWER, "/answer", "{}")
        clock.advance(1)
        val c = box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        box.complete(b.idempotencyKey)
        assertEquals(listOf(a.idempotencyKey, c.idempotencyKey), box.pending().map { it.idempotencyKey })
        box.complete("not-a-key")
        assertEquals(2, box.size())
    }

    @Test
    fun `a failed attempt backs off and the key never changes`() {
        val box = Outbox(tmp(), clock, maxBackoffMs = 60_000)
        val e = box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        box.failed(e.idempotencyKey, "SocketTimeoutException")
        assertTrue(box.due().isEmpty())
        clock.advance(4_999); assertTrue(box.due().isEmpty())
        clock.advance(1); assertEquals(e.idempotencyKey, box.due().single().idempotencyKey)
        box.failed(e.idempotencyKey, "again")
        clock.advance(9_999); assertTrue(box.due().isEmpty())
        clock.advance(1); assertEquals(1, box.due().size)
        repeat(10) { box.failed(e.idempotencyKey, "x") }
        val waited = box.pending().single().nextAttemptAt - clock.now
        assertEquals(60_000L, waited)   // capped
        assertEquals(e.idempotencyKey, box.pending().single().idempotencyKey)
        assertEquals(12, box.pending().single().attempts)
    }

    @Test
    fun `two events never share a key and a corrupt line is skipped`() {
        val file = tmp()
        val box = Outbox(file, clock)
        val a = box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        file.appendText("garbage\n")
        val b = box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        assertTrue(a.idempotencyKey != b.idempotencyKey)
        assertEquals(2, box.pending().size)
    }

    @Test
    fun `a late position queued during a Help's back-off waits it out and does not send the Help early`() {
        // C-20.b (Wear emulator, run 46335670286): a 503, then the late position queued 4 s later sent the
        // Help again 993 ms before its back-off ended.
        val box = Outbox(tmp(), clock)
        val help = box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        box.failed(help.idempotencyKey, "server answered 503")
        clock.advance(4_000)
        val position = box.enqueue(Outbox.KIND_HELP_LOCATION, "/help/location", """{"lat":1}""")
        assertTrue("nothing goes before the Help's back-off ends", box.due().isEmpty())
        assertEquals(clock.now + 1_000, box.nextAttemptAt())
        clock.advance(1_000)
        assertEquals(listOf(help.idempotencyKey, position.idempotencyKey), box.due().map { it.idempotencyKey })
    }

    @Test
    fun `a new Help is still due at once and takes a backing-off queue with it`() {
        // Negative control for the rule above: a new emergency never waits behind an older back-off (D-092).
        val box = Outbox(tmp(), clock)
        val first = box.enqueue(Outbox.KIND_FALL_STARTED, "/fall", "{}")
        box.failed(first.idempotencyKey, "server answered 503")
        clock.advance(1_000)
        val help = box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        assertEquals(listOf(first.idempotencyKey, help.idempotencyKey), box.due().map { it.idempotencyKey })
    }

    @Test
    fun `a late position with nothing backing off is due at once`() {
        val box = Outbox(tmp(), clock)
        box.enqueue(Outbox.KIND_HELP_LOCATION, "/help/location", "{}")
        assertEquals(1, box.due().size)
        assertEquals(0L, box.nextAttemptAt())
    }

    @Test
    fun `the next attempt time is the earliest wait in the queue, and none when it is empty`() {
        val box = Outbox(tmp(), clock)
        assertEquals(null, box.nextAttemptAt())
        val e = box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        box.failed(e.idempotencyKey, "x")
        assertEquals(clock.now + 5_000, box.nextAttemptAt())
    }
}
