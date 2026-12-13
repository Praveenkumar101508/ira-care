package care.ira.watch.voice

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The watch's own reading of a call for help on the Talk path (safety audit R5, D-160). */
class TalkHelpTest {
    @Test fun aCallForHelpIsHeardInPlainWordsAndInTheCommonestRedFlags() {
        listOf(
            "help", "Help me", "HELP", "I need help please", "I've fallen and I can't get up", "I fell in the kitchen",
            "I can't breathe", "there's a lot of blood, I'm bleeding", "I'm on the floor", "call an ambulance",
            "it's an emergency", "I think I'm having a stroke", "chest pain", "I’ve fallen", "I'm stuck", "ring 999",
        ).forEach { assertTrue(it, TalkHelp.looksLikeHelp(it)) }
    }

    @Test fun ordinaryTalkIsNotACallForHelp() {
        listOf(
            "Good morning IRA", "what's for tea", "I had a lovely walk this morning", "my daughter is coming at ten",
            "I fell asleep in front of the telly", "it's a lovely day", "what's on today", "remind me to ring Sam",
            "the kettle's broken",
        ).forEach { assertFalse(it, TalkHelp.looksLikeHelp(it)) }
    }

    @Test fun sayingYouDoNotNeedHelpOrAskingAboutTheHelpButtonIsNotACall() {
        assertFalse(TalkHelp.looksLikeHelp("I don't need help"))
        assertFalse(TalkHelp.looksLikeHelp("I do not need any help thank you"))
        assertFalse(TalkHelp.looksLikeHelp("what does the help button do"))
        // Any other "help" in the same breath still counts, as on the server.
        assertTrue(TalkHelp.looksLikeHelp("I don't need help, oh, help, I've fallen"))
    }

    @Test fun theSpokenLineMakesNoPromiseThatHelpIsComing() {
        val line = TalkHelp.HEARD_WITHOUT_SERVER
        assertTrue(line.contains("sending a help request"))
        assertFalse(line.contains("help is on its way") || line.contains("someone is coming"))
    }
}
