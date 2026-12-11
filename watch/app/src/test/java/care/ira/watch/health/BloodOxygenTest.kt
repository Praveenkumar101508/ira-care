package care.ira.watch.health

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.Instant
import java.time.ZoneId

/** Blood oxygen is a wellness reading only (D-142): what each status means, the words, the schedule. */
class BloodOxygenTest {
    private val at = Instant.parse("2026-12-09T10:00:00Z")
    private val utc = ZoneId.of("UTC")

    @Test fun `only a completed measurement is a reading, and still measuring is no answer yet`() {
        assertEquals(Spo2Result.Reading(97, at), BloodOxygen.fromStatus(BloodOxygen.STATUS_MEASUREMENT_COMPLETED, 97, at))
        assertNull(BloodOxygen.fromStatus(BloodOxygen.STATUS_CALCULATING, 0, at))
        assertEquals(Spo2Result.TryAgain("moving"), BloodOxygen.fromStatus(BloodOxygen.STATUS_DEVICE_MOVING, 0, at))
        assertEquals(Spo2Result.TryAgain("low_signal"), BloodOxygen.fromStatus(BloodOxygen.STATUS_LOW_SIGNAL, 0, at))
        assertEquals(Spo2Result.TryAgain("timeout"), BloodOxygen.fromStatus(BloodOxygen.STATUS_TIMEOUT, 0, at))
        assertEquals(Spo2Result.TryAgain("status_-9"), BloodOxygen.fromStatus(-9, 0, at))
        assertNull(BloodOxygen.fromStatus(1, 0, at))
    }

    @Test fun `an implausible completed value is never shown as a reading`() {
        assertEquals(Spo2Result.TryAgain("implausible"), BloodOxygen.fromStatus(BloodOxygen.STATUS_MEASUREMENT_COMPLETED, 0, at))
        assertEquals(Spo2Result.TryAgain("implausible"), BloodOxygen.fromStatus(BloodOxygen.STATUS_MEASUREMENT_COMPLETED, 101, at))
    }

    @Test fun `every reading says not for medical use and no line ever judges the value`() {
        for (p in listOf(70, 85, 92, 99)) {
            val w = BloodOxygen.words(Spo2Result.Reading(p, at))
            assertTrue(w, w.contains("not for medical use"))
            for (judgement in listOf("low", "normal", "danger", "doctor", "help", "alert")) assertFalse(w, w.lowercase().contains(judgement))
        }
        assertTrue(BloodOxygen.words(Spo2Result.NotAvailable).contains("not available"))
    }

    @Test fun `the reading sent to the server is the spo2 kind with its time`() {
        assertEquals(mapOf("kind" to "spo2", "value" to 96, "recorded_at" to "2026-12-09T10:00:00Z"), BloodOxygen.toReading(Spo2Result.Reading(96, at)))
    }

    @Test fun `a build without the SDK has no blood oxygen`() {
        assertFalse(BloodOxygen.Unavailable.available)
        var got: Spo2Result? = null
        BloodOxygen.Unavailable.measure { got = it }
        assertEquals(Spo2Result.NotAvailable, got)
    }

    @Test fun `the watch measures by itself only on the wrist, when idle, in the day, spaced out and a few times a day`() {
        val s = Spo2Schedule()
        assertTrue(s.due(at, utc, null, 0, onWrist = true, busy = false))
        assertFalse(s.due(at, utc, null, 0, onWrist = false, busy = false))
        assertFalse(s.due(at, utc, null, 0, onWrist = true, busy = true))
        assertFalse(s.due(at, utc, null, 3, onWrist = true, busy = false))
        assertFalse(s.due(Instant.parse("2026-12-09T23:00:00Z"), utc, null, 0, onWrist = true, busy = false))
        assertFalse(s.due(at, utc, at.minusSeconds(3600), 1, onWrist = true, busy = false))
        assertTrue(s.due(at, utc, at.minusSeconds(5 * 3600), 1, onWrist = true, busy = false))
    }

    @Test fun `nothing on the alert path uses blood oxygen`() {
        val main = File("src/main/java/care/ira/watch")
        val users = main.walkTopDown().filter { it.isFile && it.extension == "kt" && it.parentFile.name != "health" }
            .filter { f -> f.readText().let { it.contains("BloodOxygen") || it.contains("Spo2Result") || it.contains("spo2") } }
            .map { it.relativeTo(main).path }.toSet()
        assertEquals(setOf("service/CareDependencies.kt", "ui/MainActivity.kt"), users)
    }
}
