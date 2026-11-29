package care.ira.watch.outbox

import care.ira.watch.api.ApiOutcome
import care.ira.watch.checkin.FakeClock
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OutboxDrainTest {
    private val clock = FakeClock(1_000_000)
    private fun tmp() = File.createTempFile("outbox", ".jsonl").also { it.delete() }

    @Test fun twoPassesAtOnceSendAFailedHelpOnceAndRespectItsBackOff() {
        val box = Outbox(tmp(), clock)
        box.enqueue(Outbox.KIND_HELP, "/api/v1/care/devices/me/help", "{}")
        val sends = AtomicInteger()
        val inFirstSend = CountDownLatch(1)
        val release = CountDownLatch(1)
        val handler = object : OutboxDrain.Handler {
            override fun send(event: UrgentEvent): ApiOutcome<String> {
                if (sends.incrementAndGet() == 1) { inFirstSend.countDown(); release.await(5, TimeUnit.SECONDS) }
                return ApiOutcome.Offline("503")
            }
        }
        val first = Thread { OutboxDrain.pass(box, handler) }.apply { start() }
        assertTrue(inFirstSend.await(5, TimeUnit.SECONDS))
        // A second pass starts while the first is still waiting for the server.
        val second = Thread { OutboxDrain.pass(box, handler) }.apply { start() }
        Thread.sleep(200)
        release.countDown()
        first.join(5_000); second.join(5_000)
        assertEquals("the second pass saw the back-off, not a due Help", 1, sends.get())
        assertEquals(1, box.size())
        // After the back-off (5 s for the first failure) the Help is due again.
        clock.advance(5_000)
        assertFalse(OutboxDrain.pass(box, handler))
        assertEquals(2, sends.get())
    }

    @Test fun aDeliveredEventIsRemovedAndARefusalIsNotRetried() {
        val box = Outbox(tmp(), clock)
        box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        box.enqueue(Outbox.KIND_ANSWER, "/answer", "{}")
        val seen = mutableListOf<String>()
        val ok = OutboxDrain.pass(box, object : OutboxDrain.Handler {
            override fun send(event: UrgentEvent): ApiOutcome<String> =
                if (event.path == "/help") ApiOutcome.Ok("{}") else ApiOutcome.Failed(422, "no")
            override fun delivered(event: UrgentEvent, body: String) { seen += "delivered ${event.path}" }
            override fun refused(event: UrgentEvent, status: Int) { seen += "refused ${event.path} $status" }
        })
        assertTrue(ok)
        assertEquals(listOf("delivered /help", "refused /answer 422"), seen)
        assertEquals(0, box.size())
    }

    @Test fun aClockMovedBackDoesNotHoldAFailedHelp() {
        val box = Outbox(tmp(), clock)
        box.enqueue(Outbox.KIND_HELP, "/help", "{}")
        val off = object : OutboxDrain.Handler { override fun send(event: UrgentEvent): ApiOutcome<String> = ApiOutcome.Offline("503") }
        assertFalse(OutboxDrain.pass(box, off))
        assertTrue("backing off: not due yet", box.due().isEmpty())
        // The clock is corrected back by a day: the Help is due now, not in a day.
        clock.now -= 24 * 3_600_000L
        assertEquals(1, box.due().size)
        // Negative control: an ordinary wait within the back-off is still respected.
        clock.now += 24 * 3_600_000L
        assertTrue(box.due().isEmpty())
    }
}
