package care.ira.watch.ui

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * The watch's share of the one visual language (docs/design/UI.md). The colours are the dark
 * variants of the dashboard's tokens (dashboard/src/app/globals.css) and the family app's theme
 * (mobile/src/appearance/theme.ts), so a green button means the same thing on every screen a
 * family sees. Nothing in the watch UI names a colour or a size outside this file.
 *
 * The face is black: on a watch's OLED screen black costs no battery and the buttons stand out.
 */
object WatchTokens {
    val Background = Color(0xFF000000)
    val Text = Color(0xFFEEF1F0)
    val Muted = Color(0xFFA6B3AC)
    /** Help, falls, anything that calls people now. The dashboard's `--sos` in dark mode. */
    val Sos = Color(0xFFD32F2F)
    /** Something to look at that is not an emergency: "Not OK", a doubt. The dashboard's `--urgent`. */
    val Urgent = Color(0xFFB35C00)
    /** Information and the ordinary actions: Talk, Later. The dashboard's `--notice`. */
    val Notice = Color(0xFF2F5D8A)
    /** "I'm OK", Done, Keep paired: the dashboard's `--ok`. */
    val Ok = Color(0xFF2E7D32)
    /** Rare or secondary actions: About, Unpair, Back, Not today. The dashboard's `--fill-muted` (dark). */
    val Grey = Color(0xFF4F5B55)
    /** A gentle warning line: no connection, a trouble getting a code. */
    val Warning = Color(0xFFE0C068)

    /**
     * No text on the watch is smaller than this. 14 sp, not 16: on a 1.2" face (about 227 dp across) the
     * main line, I'm OK, Help and Talk must all be on screen without scrolling, and at 16 sp with 52 dp
     * buttons Help was pushed below the fold on the fall, Help and offline screens (wear emulator, PR #251).
     */
    val TextBody = 14.sp
    /** The main line: a question, who is coming, the one status line on the face. */
    val TextTitle = 16.sp
    /** The time on the home screen: one small line under the actions, so it never pushes Help down. */
    val TextClock = 14.sp
    /** The pairing code: nine characters that must fit one line of a small round face. */
    val TextCode = 28.sp
    /** The label of a big button. */
    val TextButton = 18.sp

    /** No button is shorter than this: 44 dp, the floor every watch control has kept since PR #245. */
    val Target = 44.dp
    /** The two buttons that matter most, I'm OK and Help: taller still. */
    val BigTarget = 48.dp
    /** I'm OK during a fall countdown: the tallest button on the watch, with Help still on screen under it. */
    val FallOkTarget = 56.dp
    /** Side padding that keeps text and buttons off the round edge of the face. */
    val EdgePadding = 12.dp
    /** Top and bottom padding of a scrolling screen: the first and last row clear the round edge. */
    val EndPadding = 16.dp
    val Gap = 6.dp
}
