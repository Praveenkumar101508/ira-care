package care.ira.watch.core

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** R1: a crash leaves a small record (when, what class) that the next report carries. No personal data. */
class CrashRecorderTest {
    private fun tmp() = File.createTempFile("crash", ".json").also { it.delete() }

    @Test
    fun `a crash is recorded with its time and class and read back for the next report`() {
        val file = tmp()
        val recorder = CrashRecorder(file)
        assertNull(recorder.last())
        recorder.record(1_797_004_800_000L, IllegalStateException("Tess at 51.5,-0.12 said something private"))
        val last = recorder.last()!!
        assertEquals("2026-12-11T16:00:00Z", last.at)
        assertEquals("IllegalStateException", last.kind)
        val raw = file.readText()
        assertFalse("the message is never written: it may carry personal data", raw.contains("Tess"))
        assertFalse(raw.contains("51.5"))
    }

    @Test
    fun `an unreadable record reads as none and a nested cause names the outer class`() {
        val file = tmp()
        file.writeText("not json")
        assertNull(CrashRecorder(file).last())
        val recorder = CrashRecorder(tmp())
        recorder.record(0L, RuntimeException("outer", java.io.IOException("inner")))
        assertEquals("RuntimeException", recorder.last()!!.kind)
        assertEquals("1970-01-01T00:00:00Z", recorder.last()!!.at)
    }

    @Test
    fun `the handler records and then hands the crash to the previous handler so the process still ends`() {
        val file = tmp()
        var handed: Throwable? = null
        val previous = Thread.UncaughtExceptionHandler { _, e -> handed = e }
        val handler = CrashRecorder(file).handler(previous) { 5_000L }
        val boom = IllegalArgumentException("boom")
        handler.uncaughtException(Thread.currentThread(), boom)
        assertEquals("IllegalArgumentException", CrashRecorder(file).last()!!.kind)
        assertTrue(handed === boom)
    }
}
