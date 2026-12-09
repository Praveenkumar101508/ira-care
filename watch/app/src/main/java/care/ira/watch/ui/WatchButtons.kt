package care.ira.watch.ui

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.wear.compose.material.Button
import androidx.wear.compose.material.ButtonDefaults
import androidx.wear.compose.material.Text

/**
 * The one button of the watch: full width, never shorter than [WatchTokens.Target], a colour from
 * [WatchTokens] that says what kind of thing it does, and a description a screen reader says in full.
 * Every control on every screen is one of these, so the accessibility test has one shape to check.
 */
@Composable
fun BigButton(
    label: String,
    description: String,
    colour: Color,
    onClick: () -> Unit,
    height: Dp = WatchTokens.Target,
    enabled: Boolean = true,
) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier.fillMaxWidth().height(height).semantics { contentDescription = description },
        colors = ButtonDefaults.buttonColors(backgroundColor = colour, contentColor = Color.White),
    ) {
        Text(
            label,
            fontSize = if (height >= WatchTokens.BigTarget) WatchTokens.TextButton else WatchTokens.TextBody,
            textAlign = TextAlign.Center,
        )
    }
}
