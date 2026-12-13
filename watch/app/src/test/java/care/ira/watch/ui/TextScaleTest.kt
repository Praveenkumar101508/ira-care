package care.ira.watch.ui

import care.ira.watch.api.ProfileDto
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Test

/** R30 (D-161): the text size and the volume reach the watch in the profile, with the server's limits kept here too. */
class TextScaleTest {
    private val json = Json { ignoreUnknownKeys = true }

    @Test fun theProfileCarriesTheVolumeAndTheTextSizeWithTheShippedDefaults() {
        val older = json.decodeFromString<ProfileDto>("""{"pace":"normal","prompting_level":"standard"}""")
        assertEquals(0.8f, older.volume)
        assertEquals(1.0f, older.textScale)
        val set = json.decodeFromString<ProfileDto>("""{"pace":"slow","prompting_level":"light","volume":0.6,"text_scale":1.4}""")
        assertEquals(0.6f, set.volume)
        assertEquals(1.4f, set.textScale)
    }

    @Test fun theScaleIsClampedToTheServersRangeAndNeverShrinksTheFace() {
        assertEquals(1.0f, TextScale.clamp(1.0f))
        assertEquals(1.4f, TextScale.clamp(1.4f))
        assertEquals(1.6f, TextScale.clamp(1.6f))
        assertEquals("no smaller than the sizes the face was checked at", 1.0f, TextScale.clamp(0.5f))
        assertEquals("no larger than keeps Help on screen", 1.6f, TextScale.clamp(3f))
        assertEquals(TextScale.DEFAULT, TextScale.clamp(Float.NaN))
    }
}
