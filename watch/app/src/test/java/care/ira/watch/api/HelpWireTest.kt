package care.ira.watch.api

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test

/** R10 and R9 (D-169) on the wire: the confirm window from `/devices/me`, the cancellation, the test's answer. */
class HelpWireTest {
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false }

    @Test
    fun `the watch reads its confirm window and keeps 10 seconds when the server says nothing`() {
        val me = json.decodeFromString(DeviceMe.serializer(), """{"id":"d1","status":"paired","help":{"help_confirm_s":0}}""")
        assertEquals(0, me.help.confirmS)
        val old = json.decodeFromString(DeviceMe.serializer(), """{"id":"d1","status":"paired"}""")
        assertEquals(10, old.help.confirmS)
    }

    @Test
    fun `a cancellation says when and with what window, at its own path`() {
        val obj = json.parseToJsonElement(json.encodeToString(HelpCancelled("2026-12-13T10:00:00Z", 10))).jsonObject
        assertEquals("2026-12-13T10:00:00Z", obj["cancelled_at"]!!.jsonPrimitive.content)
        assertEquals("10", obj["confirm_window_s"]!!.jsonPrimitive.content)
        assertEquals("/api/v1/care/devices/me/help/cancelled", CareApi.PATH_HELP_CANCELLED)
    }

    @Test
    fun `the test's answer is the Help choice`() {
        val obj = json.parseToJsonElement(json.encodeToString(CheckinAnswer("", "button", "help"))).jsonObject
        assertEquals("help", obj["choice"]!!.jsonPrimitive.content)
    }
}
