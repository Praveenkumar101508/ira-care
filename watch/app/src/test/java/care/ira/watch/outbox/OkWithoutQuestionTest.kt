package care.ira.watch.outbox

import org.junit.Assert.assertTrue
import org.junit.Test

class OkWithoutQuestionTest {
    @Test
    fun `with help on its way the person is told it is still coming, never that it was cancelled`() {
        for (s in listOf(SosState.Sending, SosState.WaitingForConnection, SosState.Received, SosState.OnTheWay("Sravani"), SosState.Arrived("Sravani"))) {
            val line = OkWithoutQuestion.line(s)
            assertTrue(line, line.contains("Help is still coming"))
            assertTrue(line, !line.contains("cancel", ignoreCase = true))
        }
    }

    @Test
    fun `with nothing open the press is still answered`() {
        assertTrue(OkWithoutQuestion.line(SosState.Idle).contains("nothing to answer"))
        assertTrue(OkWithoutQuestion.line(SosState.Closed).contains("nothing to answer"))
    }
}
