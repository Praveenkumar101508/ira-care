package care.ira.watch.api

import care.ira.watch.service.DeviceState
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** R1, R8, R17 (watch side, D-168): the report's fields go on the wire under the server's names, and only when known. */
class DeviceReportFieldsTest {
    private val json = Json { explicitNulls = false; ignoreUnknownKeys = true }

    @Test
    fun `network, sim state, charging, the last crash and the battery saver travel under the server's names`() {
        val report = DeviceReport(batteryPercent = 50, network = "cellular", simState = "ready", charging = true,
            lastCrashAt = "2026-12-11T16:00:00Z", lastCrashKind = "IllegalStateException", batteryOptimisationIgnored = false)
        val obj = json.parseToJsonElement(json.encodeToString(report)).jsonObject
        assertEquals("cellular", obj["network"]!!.jsonPrimitive.content)
        assertEquals("ready", obj["sim_state"]!!.jsonPrimitive.content)
        assertEquals("true", obj["charging"]!!.jsonPrimitive.content)
        assertEquals("2026-12-11T16:00:00Z", obj["last_crash_at"]!!.jsonPrimitive.content)
        assertEquals("IllegalStateException", obj["last_crash_kind"]!!.jsonPrimitive.content)
        assertEquals("false", obj["battery_optimisation_ignored"]!!.jsonPrimitive.content)
    }

    @Test
    fun `unknown fields are left out rather than sent as null or guessed`() {
        val text = json.encodeToString(DeviceReport())
        for (name in listOf("network", "sim_state", "charging", "last_crash_at", "last_crash_kind", "battery_optimisation_ignored")) {
            assertFalse("$name in $text", text.contains("\"$name\""))
        }
    }

    @Test
    fun `the device state becomes the report with every field, the readings beside it`() {
        val state = DeviceState(battery = 14, onWrist = true, permission = true, appVersion = "1.2.3",
            outboxPending = 1, microphone = false, talkLastError = "no_speech", talkLastErrorAt = "2026-12-11T15:00:00Z",
            charging = true, network = "wifi", simState = "absent",
            lastCrashAt = "2026-12-11T14:00:00Z", lastCrashKind = "OutOfMemoryError", batteryOptimisationIgnored = true)
        val readings = listOf(Reading("steps", 12.0, "2026-12-11T15:59:00Z"))
        val r = state.report(readings)
        assertEquals(readings, r.readings)
        assertEquals(14, r.batteryPercent); assertEquals(true, r.onWrist); assertEquals(true, r.backgroundSensorPermission)
        assertEquals("1.2.3", r.appVersion); assertEquals(1, r.outboxPending); assertEquals(false, r.microphonePermission)
        assertEquals("no_speech", r.talkLastError); assertEquals("2026-12-11T15:00:00Z", r.talkLastErrorAt)
        assertEquals(true, r.charging); assertEquals("wifi", r.network); assertEquals("absent", r.simState)
        assertEquals("2026-12-11T14:00:00Z", r.lastCrashAt); assertEquals("OutOfMemoryError", r.lastCrashKind)
        assertEquals(true, r.batteryOptimisationIgnored)
        // A state that knows none of the new things sends none of them.
        val bare = DeviceState(battery = null, onWrist = null, permission = null, appVersion = "1.2.3").report(emptyList())
        assertEquals(null, bare.charging); assertEquals(null, bare.network); assertEquals(null, bare.lastCrashKind)
    }

    @Test
    fun `an off-wrist impact has its own path and body`() {
        assertEquals("/api/v1/care/devices/me/impact-off-wrist", CareApi.PATH_IMPACT_OFF_WRIST)
        val impact = json.parseToJsonElement(json.encodeToString(ImpactOffWrist(6.2, "2026-12-11T16:00:00Z"))).jsonObject
        assertEquals("6.2", impact["peak_g"]!!.jsonPrimitive.content)
        assertEquals("2026-12-11T16:00:00Z", impact["recorded_at"]!!.jsonPrimitive.content)
        assertTrue(impact.keys == setOf("peak_g", "recorded_at"))
    }
}
