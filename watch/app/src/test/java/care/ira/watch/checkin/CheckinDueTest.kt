package care.ira.watch.checkin

import care.ira.watch.api.CareApi
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CheckinDueTest {
    @Test
    fun `a check-in whose answer is still in the outbox is not asked again`() {
        val pending = listOf("/api/v1/care/devices/me/help", CheckinDue.answerPath("c1"))
        assertTrue(CheckinDue.settledOnWatch(pending, "c1"))
    }

    @Test
    fun `one reported missed and not yet sent is not asked again either`() {
        assertTrue(CheckinDue.settledOnWatch(listOf(CheckinDue.missedPath("c2")), "c2"))
    }

    @Test
    fun `another check-in, or nothing waiting, is asked as usual (negative control)`() {
        assertFalse(CheckinDue.settledOnWatch(listOf(CheckinDue.answerPath("c1")), "c3"))
        assertFalse(CheckinDue.settledOnWatch(emptyList(), "c1"))
    }

    @Test
    fun `the paths are exactly the ones the outbox is given`() {
        assertEquals(CareApi.pathAnswer("c9"), CheckinDue.answerPath("c9"))
        assertEquals(CareApi.pathMissed("c9"), CheckinDue.missedPath("c9"))
    }
}
