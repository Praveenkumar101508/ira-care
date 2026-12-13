package care.ira.watch.api

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** R17, R1: the report's new fields go on the wire under the server's names, and only when known. */
class DeviceReportFieldsTest {
    private val json = Json { explicitNulls = false; ignoreUnknownKeys = true }

    @Test
    fun `network, sim state, charging, the last crash and the battery exemption travel under the server's names`() {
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
    fun `the profile carries the Help button settings with safe defaults`() {
        val p = json.decodeFromString<ProfileDto>("""{"pace":"normal"}""")
        assertEquals(10, p.helpConfirmS)
        assertEquals(0, p.helpHoldMs)
        assertEquals(120, p.fallbackAfterS)
        val set = json.decodeFromString<ProfileDto>("""{"help_confirm_s":0,"help_hold_ms":2000,"fallback_after_s":300}""")
        assertEquals(0, set.helpConfirmS); assertEquals(2000, set.helpHoldMs); assertEquals(300, set.fallbackAfterS)
    }

    @Test
    fun `a cancelled Help and an off-wrist impact have their own paths and bodies`() {
        assertEquals("/api/v1/care/devices/me/help/cancelled", CareApi.PATH_HELP_CANCELLED)
        assertEquals("/api/v1/care/devices/me/impact-off-wrist", CareApi.PATH_IMPACT_OFF_WRIST)
        val cancelled = json.parseToJsonElement(json.encodeToString(HelpCancelled("2026-12-11T16:00:00Z", 10))).jsonObject
        assertEquals("10", cancelled["confirm_window_s"]!!.jsonPrimitive.content)
        assertEquals("2026-12-11T16:00:00Z", cancelled["cancelled_at"]!!.jsonPrimitive.content)
        val impact = json.parseToJsonElement(json.encodeToString(ImpactOffWrist(6.2, "2026-12-11T16:00:00Z"))).jsonObject
        assertEquals("6.2", impact["peak_g"]!!.jsonPrimitive.content)
        assertTrue(impact.containsKey("recorded_at"))
    }

    @Test
    fun `an sos test press is a Help request via sos_test`() {
        val body = json.encodeToString(HelpRequest(via = "sos_test"))
        assertTrue(body.contains("\"via\":\"sos_test\""))
    }
}
