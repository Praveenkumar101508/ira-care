package care.ira.watch.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * A pilot build of the watch says "Trial, not for sale" under About (D-144): a trial can run before the
 * product is sold only if the watch is plainly marked. The flag is set at build time (IRA_PILOT_BUILD=1)
 * and is off in every other build. Checked on the source and the build file, like the other UI contracts.
 */
class PilotLabelTest {
    private val main = File("src/main/java/care/ira/watch/ui/MainActivity.kt").readText()
    private val gradle = File("build.gradle.kts").readText()

    private fun body(screen: String): String {
        val start = main.indexOf("private fun $screen(")
        assertTrue("no $screen", start >= 0)
        return main.substring(start, main.indexOf("\n    }\n", start))
    }

    @Test
    fun `the label is the same words as the phone app and the dashboard`() {
        assertEquals("Trial, not for sale", PILOT_LABEL)
        assertEquals(PILOT_LABEL, Regex("""PILOT_LABEL = 'Trial, not for sale'""").find(File("../../mobile/src/pilotBuild.ts").readText())?.value?.substringAfter("'")?.substringBefore("'"))
        assertTrue(File("../../dashboard/src/lib/pilotBuild.ts").readText().contains("PILOT_LABEL = 'Trial, not for sale'"))
    }

    @Test
    fun `About shows the label only in a pilot build`() {
        val about = body("AboutScreen")
        assertTrue("About does not read the pilot flag", about.contains("if (BuildConfig.PILOT_BUILD)"))
        assertTrue("About does not show the label", about.contains("PILOT_LABEL"))
    }

    @Test
    fun `the flag comes from IRA_PILOT_BUILD at build time and is off otherwise`() {
        assertTrue(gradle.contains("""buildConfigField("boolean", "PILOT_BUILD", (System.getenv("IRA_PILOT_BUILD") == "1").toString())"""))
        // Negative control: no build file or workflow turns it on by default.
        assertFalse(gradle.contains("\"PILOT_BUILD\", \"true\""))
        val workflows = File("../../.github/workflows").listFiles()!!.filter { it.extension == "yml" }
        assertTrue(workflows.isNotEmpty())
        for (w in workflows) assertFalse("${w.name} sets IRA_PILOT_BUILD", w.readText().contains("IRA_PILOT_BUILD: \"1\"") || w.readText().contains("IRA_PILOT_BUILD=1"))
    }
}
