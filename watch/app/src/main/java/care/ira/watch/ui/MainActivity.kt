package care.ira.watch.ui

import android.Manifest
import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.Density
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.clearAndSetSemantics
import care.ira.watch.checkin.NotOk
import care.ira.watch.outbox.SosWords
import kotlinx.coroutines.delay
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.runtime.LaunchedEffect
import care.ira.watch.pairing.WatchCodeLoop
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.wear.compose.material.MaterialTheme
import androidx.compose.foundation.lazy.LazyColumn
import androidx.wear.compose.material.Text
import care.ira.watch.R
import care.ira.watch.api.ApiOutcome
import care.ira.watch.BuildConfig
import care.ira.watch.outbox.SosState
import care.ira.watch.checkin.ReminderButtons
import care.ira.watch.checkin.ReminderChoice
import care.ira.watch.outbox.VisitState
import care.ira.watch.pairing.PairingHint
import care.ira.watch.pairing.PairingStore
import care.ira.watch.pairing.Unpairing
import care.ira.watch.service.CareDependencies
import care.ira.watch.api.HealthReadingDto
import care.ira.watch.health.BloodOxygen
import care.ira.watch.health.Spo2Result
import care.ira.watch.service.CareForegroundService
import care.ira.watch.service.SyncWorker
import care.ira.watch.service.WatchStatus
import care.ira.watch.testserver.TestServer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * One screen at a time, large text and large buttons, every colour and size from [WatchTokens]
 * (docs/design/UI.md): pairing (until the watch has a token), permission (until background
 * sensors are allowed), then the home screen, which is a clock first and shows the one thing that
 * matters now: a fall countdown, a Help request and who is coming, a question, a reminder, or
 * "All well" with I'm OK, Help and Talk. From home, About shows the open-source licences.
 */
/** What a pilot build says under About (BuildConfig.PILOT_BUILD, D-144); the phone app and the dashboard say the same. */
const val PILOT_LABEL = "Trial, not for sale"

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // What happened, never who: the emulator journey reads this when a screen closes by itself.
        android.util.Log.i("IraMain", "created restored=${savedInstanceState != null}")
        val deps = CareDependencies.get(this)
        if (HomePolicy.backDoesNothing(BuildConfig.PLATFORM)) {
            onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
                override fun handleOnBackPressed() { /* the home screen: nowhere to go back to */ }
            })
        }
        if (deps.pairing.isPaired) {
            CareForegroundService.start(this)
            SyncWorker.schedule(this)
        }
        setContent {
            MaterialTheme {
                val status by deps.statusFlow().collectAsStateWithLifecycle()
                // Saved across a recreation of the activity: the unpair warning closed by itself in the emulator
                // journey with neither button pressed (job 148846284675), as a plain remember would after one.
                var unpairing by rememberSaveable { mutableStateOf(false) }
                var about by rememberSaveable { mutableStateOf(false) }
                var bloodOxygen by remember { mutableStateOf(false) }
                // Debug builds only: the test server's address (src/debug TestServer). Null in release.
                var testServer by remember { mutableStateOf(false) }
                val addressScreen = TestServer.addressScreen
                BackHandler(enabled = about) { about = false }
                BackHandler(enabled = bloodOxygen) { deps.spo2.cancel(); bloodOxygen = false }
                BackHandler(enabled = testServer) { testServer = false }
                // Back on the unpair screen keeps the watch paired and returns home, as "Keep paired" does;
                // without it Back closed IRA altogether.
                BackHandler(enabled = unpairing) { unpairing = false }
                // R30 (D-161): the person's text size from their profile scales every sp on the face, in one
                // place, so the buttons' sizes (dp) and the floor in WatchTokens are untouched.
                val textScale by deps.textScale.collectAsStateWithLifecycle()
                val density = LocalDensity.current
                CompositionLocalProvider(LocalDensity provides Density(density.density, density.fontScale * TextScale.clamp(textScale))) {
                when {
                    about -> AboutScreen(onBack = { about = false })
                    // Never over a fall countdown or a Help request: those always come first.
                    bloodOxygen && status.fallCountdown == null && status.helpConfirm == null &&
                        (status.sos is SosState.Idle || status.sos is SosState.Closed) ->
                        BloodOxygenScreen(deps, onBack = { deps.spo2.cancel(); bloodOxygen = false })
                    testServer && !status.paired && addressScreen != null -> addressScreen { testServer = false }
                    !status.paired -> {
                        if (unpairing) android.util.Log.i("IraUnpair", "closed: the watch is not paired")
                        unpairing = false
                        PairingScreen(deps, onTestServer = if (addressScreen != null) ({ testServer = true }) else null) }
                    !status.permissionGranted -> PermissionScreen(deps)
                    unpairing -> UnpairScreen(deps, status, onKeep = { unpairing = false })
                    else -> HomeScreen(
                        onUnpair = { unpairing = true },
                        onAbout = { about = true },
                        onBloodOxygen = if (deps.spo2.available) ({ bloodOxygen = true }) else null,
                        question = status.question, listening = status.listening,
                        lastAnswer = status.lastAnswer, sos = status.sos, online = status.online, visit = status.visit,
                        fallCountdown = status.fallCountdown,
                        onOk = { CareForegroundService.send(this, CareForegroundService.ACTION_OK) },
                        onHelp = { CareForegroundService.send(this, CareForegroundService.ACTION_HELP) },
                        helpConfirm = status.helpConfirm,
                        onHelpYes = { CareForegroundService.send(this, CareForegroundService.ACTION_HELP_YES) },
                        onHelpNo = { CareForegroundService.send(this, CareForegroundService.ACTION_HELP_NO) },
                        onTalk = { CareForegroundService.send(this, CareForegroundService.ACTION_TALK) },
                        onNotOk = { CareForegroundService.send(this, CareForegroundService.ACTION_NOT_OK) },
                        sosSinceMillis = status.sosSinceMillis,
                        onSosShown = { deps.sosShown(it) },
                        talking = status.talking,
                        activityLine = status.activityLine,
                        caption = status.caption,
                        reminderChoices = ReminderButtons.visible(status.reminderKind, status.fallCountdown,
                            status.sos !is SosState.Idle && status.sos !is SosState.Closed),
                        onChoice = { CareForegroundService.sendChoice(this, it) },
                    )
                }
                }
            }
        }
    }

    @Composable
    private fun PairingScreen(deps: CareDependencies, onTestServer: (() -> Unit)? = null) {
        // A TextFieldValue, not a String: it keeps the keyboard's composing word (WatchFieldOptions).
        var code by remember { mutableStateOf(TextFieldValue("")) }
        var message by remember { mutableStateOf("") }
        // Why the last try failed, under the message: "No connection" alone could not be told
        // apart on a real watch (8 December 2026). The message itself stays as it was.
        var detail by remember { mutableStateOf("") }
        val scope = rememberCoroutineScope()
        val pair: () -> Unit = {
            scope.launch {
                message = "Pairing…"
                detail = ""
                val outcome = withContext(Dispatchers.IO) { deps.api.pair(PairingStore.normalise(code.text), BuildConfig.VERSION_NAME) }
                message = when (outcome) {
                    is ApiOutcome.Ok -> {
                        deps.pairing.save(outcome.value.deviceToken, outcome.value.id, outcome.value.personId)
                        deps.status.value = deps.status.value.copy(paired = true)
                        CareForegroundService.start(this@MainActivity)
                        SyncWorker.schedule(this@MainActivity)
                        "Paired."
                    }
                    is ApiOutcome.Offline -> { detail = PairingHint.why(outcome.reason); "No connection. Try again." }
                    is ApiOutcome.Unauthorised, is ApiOutcome.Failed -> "That code was not recognised."
                }
            }
        }
        // The code this watch shows: the family types it on the dashboard and the watch pairs
        // itself with what it is handed (WatchCodeLoop). Nothing is typed on the watch.
        var shown by remember { mutableStateOf<WatchCodeLoop.Shown>(WatchCodeLoop.Shown.Asking) }
        LaunchedEffect(Unit) {
            val loop = WatchCodeLoop(
                start = { withContext(Dispatchers.IO) { deps.api.watchCode(android.os.Build.MODEL ?: "", BuildConfig.VERSION_NAME) } },
                check = { secret -> withContext(Dispatchers.IO) { deps.api.checkWatchCode(secret) } },
            )
            val pairingCode = loop.run { shown = it }
            code = fieldValue(pairingCode)
            pair()
        }
        // Scrolls, like UnpairScreen: with the code and the Keyboard button the screen is taller
        // than a small round face. The typed-code field and Pair come straight after the code.
        WatchScreen {
            Text(getString(R.string.pair_title), fontSize = WatchTokens.TextTitle, textAlign = TextAlign.Center, modifier = Modifier.semantics { heading() })
            Spacer(Modifier.height(WatchTokens.Gap))
            when (val s = shown) {
                is WatchCodeLoop.Shown.Asking -> Text("Getting a code…", fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center)
                is WatchCodeLoop.Shown.Code -> {
                    Text(
                        s.code, fontSize = WatchTokens.TextCode, fontWeight = FontWeight.Bold, letterSpacing = 2.sp, textAlign = TextAlign.Center,
                        // Read out one character at a time.
                        modifier = Modifier.semantics { contentDescription = "Code " + s.code.filter { it != '-' }.toList().joinToString(" ") },
                    )
                    Text("Type it on the family dashboard.", fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center)
                }
                is WatchCodeLoop.Shown.Trouble -> Text(s.line, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Warning)
            }
            Spacer(Modifier.height(WatchTokens.Gap))
            Text(getString(R.string.pair_hint), fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Muted)
            Spacer(Modifier.height(WatchTokens.Gap))
            WatchTextField(
                value = code,
                onValueChange = { code = it },
                description = "Code from the family app",
                placeholder = "Tap here to type",
                onDone = { if (PairingStore.looksLikePairingCode(code.text)) pair() },
            )
            Spacer(Modifier.height(WatchTokens.Gap))
            BigButton(
                label = getString(R.string.pair_button), description = "Pair. Joins this watch to the family's IRA CARE.",
                colour = WatchTokens.Ok, onClick = pair, enabled = PairingStore.looksLikePairingCode(code.text),
            )
            // Says why Pair is still grey, rather than nothing happening (8 December 2026).
            val typedHint = PairingHint.of(code.text)
            if (typedHint.isNotEmpty() && message.isEmpty()) Text(typedHint, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Muted)
            if (message.isNotEmpty()) Text(message, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            if (detail.isNotEmpty()) Text(detail, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Muted)
            Spacer(Modifier.height(WatchTokens.Gap))
            // The watch keyboard does not reach the field above on Galaxy watches (WatchKeyboard):
            // this opens Wear OS's own input screen instead. A code it returns goes into the field
            // and, when it has the shape of a pairing code, pairing starts straight away, so nobody
            // has to scroll back up to Pair on a small face.
            KeyboardButton(
                title = "Code from the family app",
                description = "Type the code on the watch keyboard",
                onText = { typed ->
                    code = fieldValue(typed)
                    val looksRight = PairingStore.looksLikePairingCode(typed)
                    message = if (looksRight) "" else "That does not look like a code. Check it and try again."
                    if (looksRight) pair()
                },
                onUnavailable = { message = "No keyboard on this watch. Use the box above." },
            )
            if (onTestServer != null) {
                Spacer(Modifier.height(WatchTokens.Gap))
                BigButton(label = "Test server…", description = "Test server address. Test build only.", colour = WatchTokens.Grey, onClick = onTestServer)
            }
        }
    }

    /** Unpairing: refused while something urgent is unfinished, otherwise a plain warning and
     *  "Keep paired" first. The server is asked before anything changes here (Unpairing). */
    @Composable
    private fun UnpairScreen(deps: CareDependencies, status: WatchStatus, onKeep: () -> Unit) {
        val scope = rememberCoroutineScope()
        var message by remember { mutableStateOf("") }
        var busy by remember { mutableStateOf(false) }
        val check = Unpairing.check(status.urgentPending, status.sos, status.fallCountdown)
        // The count of readings waiting is read once, when the screen opens: readings go every few seconds,
        // and with the live count the "readings not yet sent" sentence came and went, moving both buttons up
        // and down a line under the person's finger (emulator journey job 149442726926: two taps on Unpair,
        // neither reached it).
        val unsent = remember { status.queued }
        // Scrolls: on a small round face the warning (longer when readings are waiting) can push the
        // Unpair button to the very edge, where a tap meant for it is lost or lands on Keep paired.
        WatchScreen {
            val text = when (check) {
                is Unpairing.Check.Refused -> check.reason
                Unpairing.Check.Allowed -> message.ifEmpty { Unpairing.warning(unsent) }
            }
            Text(text, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            Spacer(Modifier.height(WatchTokens.Gap))
            BigButton(label = "Keep paired", description = "Keep paired. Nothing changes.", colour = WatchTokens.Ok,
                // Logged like "confirmed" below, so a journey whose unpair went home says which button was pressed.
                onClick = { android.util.Log.i("IraUnpair", "kept"); onKeep() })
            if (check is Unpairing.Check.Allowed) {
                Spacer(Modifier.height(WatchTokens.Gap))
                BigButton(
                    label = if (busy) "Unpairing…" else "Unpair",
                    description = "Unpair. IRA stops watching over you and your family and carers are told.",
                    colour = WatchTokens.Grey, enabled = !busy,
                    onClick = {
                        busy = true
                        // What happened, never who: the emulator journey reads these when unpairing stalls.
                        android.util.Log.i("IraUnpair", "confirmed")
                        scope.launch {
                            val result = withContext(Dispatchers.IO) { deps.unpairWatch() }
                            android.util.Log.i("IraUnpair", "result=${result::class.simpleName}")
                            busy = false
                            if (result is Unpairing.Result.NotNow) message = result.reason
                        }
                    },
                )
            }
        }
    }

    /** About, Open-source licences: the notices this build carries (Notices), as a scrolling list.
     *  A plain LazyColumn, not Wear's ScalingLazyColumn: Wear Compose 1.4.0 reads the global
     *  reduce_motion setting for it, which an app targeting SDK 35 may not read, and the app crashed with
     *  a SecurityException as About opened on the Wear OS image (emulator journey, 9 December 2026). */
    /** Measures once when opened: keep still, then the value with "not for medical use", sent only if
     *  the person shares blood oxygen. Never a warning, whatever the value (D-142). */
    @Composable
    private fun BloodOxygenScreen(deps: CareDependencies, onBack: () -> Unit) {
        var result by remember { mutableStateOf<Spo2Result?>(null) }
        var attempt by remember { mutableStateOf(0) }
        val scope = rememberCoroutineScope()
        LaunchedEffect(attempt) {
            result = null
            deps.spo2.measure { r ->
                result = r
                if (r is Spo2Result.Reading) scope.launch(Dispatchers.IO) {
                    deps.api.health(listOf(HealthReadingDto("spo2", r.percent.toDouble(), r.at.toString())))
                }
            }
        }
        WatchScreen {
            Text("Blood oxygen", fontSize = WatchTokens.TextTitle, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().semantics { heading() })
            Spacer(Modifier.height(WatchTokens.Gap))
            val r = result
            Text(if (r == null) "Measuring. Keep your arm still and rest it on a table." else BloodOxygen.words(r),
                fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Text)
            Spacer(Modifier.height(WatchTokens.Gap))
            if (r != null && r !is Spo2Result.NotAvailable) {
                BigButton(label = "Measure again", description = "Measure blood oxygen again.", colour = WatchTokens.Notice, onClick = { attempt += 1 })
                Spacer(Modifier.height(WatchTokens.Gap))
            }
            BigButton(label = "Back", description = "Back to the watch face.", colour = WatchTokens.Grey, onClick = onBack)
        }
    }

    @Composable
    private fun AboutScreen(onBack: () -> Unit) {
        val text = remember { runCatching { Notices.read { assets.open(it) } }.getOrElse { "The notices could not be read: ${it.message}" } }
        val paragraphs = remember(text) { Notices.paragraphs(text) }
        LazyColumn(modifier = Modifier.fillMaxSize().padding(horizontal = WatchTokens.EdgePadding)) {
            if (BuildConfig.PILOT_BUILD) {
                // A pilot build is marked as a trial here, where the build's own notices are (D-144).
                item { Text(PILOT_LABEL, fontSize = WatchTokens.TextTitle, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth()) }
            }
            item {
                Text("Open-source licences", fontSize = WatchTokens.TextTitle, textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth().semantics { heading() })
            }
            item { BigButton(label = "Back", description = "Back to the watch face.", colour = WatchTokens.Grey, onClick = onBack) }
            items(paragraphs.size) { i -> Text(paragraphs[i], fontSize = WatchTokens.TextBody, color = WatchTokens.Text) }
        }
    }

    /** Permissions granted in Settings (or at first boot) take effect as soon as the person is
     *  back here, rather than leaving them on the permission screen until a restart. */
    override fun onResume() {
        super.onResume()
        val deps = CareDependencies.get(this)
        val granted = deps.sensors.backgroundPermissionGranted()
        if (deps.status.value.permissionGranted != granted) deps.status.value = deps.status.value.copy(permissionGranted = granted)
    }

    @Composable
    private fun PermissionScreen(deps: CareDependencies) {
        val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
            val granted = deps.sensors.backgroundPermissionGranted()
            deps.status.value = deps.status.value.copy(permissionGranted = granted)
            // Paired, and now allowed to run in the foreground: start the care service
            // (pairing could not, before this grant; see ForegroundPermission).
            if (deps.pairing.isPaired) CareForegroundService.start(this@MainActivity)
            // Background body sensors can only be allowed from system settings: go there only if
            // it is still missing after the dialog.
            if (HomePolicy.needsSettings(granted)) {
                startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    android.net.Uri.fromParts("package", packageName, null)))
            }
        }
        WatchScreen {
            Text(getString(R.string.permission_title), fontSize = WatchTokens.TextTitle, textAlign = TextAlign.Center, modifier = Modifier.semantics { heading() })
            Spacer(Modifier.height(WatchTokens.Gap))
            Text(getString(R.string.permission_hint), fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center)
            Spacer(Modifier.height(WatchTokens.Gap))
            BigButton(label = getString(R.string.permission_button), description = "Allow. Opens the permission questions.", colour = WatchTokens.Ok, onClick = {
                launcher.launch(arrayOf(Manifest.permission.BODY_SENSORS, Manifest.permission.ACTIVITY_RECOGNITION,
                    Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS,
                    Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION))
            })
        }
    }
}

/**
 * Every screen scrolls and keeps its first and last row off the round edge, so no control is ever
 * where a finger cannot reach it or a tap is lost (the sweep of 8 and 9 December 2026).
 */
@Composable
fun WatchScreen(content: @Composable () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState())
            .padding(horizontal = WatchTokens.EdgePadding, vertical = WatchTokens.EndPadding),
        verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally,
    ) { content() }
}

/**
 * The home screen: whichever of the fall countdown, a Help request, a question, a reminder or the
 * quiet face is true now, each with at most the few buttons that matter then (3b). The main line is
 * [FaceText.main] in every case, so what is spoken, shown and checked by the emulator journey is one
 * sentence; the screens differ in what sits around it.
 */
@Composable
fun HomeScreen(
    question: String?, listening: Boolean, lastAnswer: String?, sos: SosState, online: Boolean,
    onOk: () -> Unit, onHelp: () -> Unit, fallCountdown: Int? = null,
    onTalk: () -> Unit = {}, talking: Boolean = false, visit: VisitState = VisitState.None,
    onUnpair: () -> Unit = {},
    onAbout: () -> Unit = {},
    onBloodOxygen: (() -> Unit)? = null,
    reminderChoices: List<ReminderChoice> = emptyList(), onChoice: (ReminderChoice) -> Unit = {},
    activityLine: String? = null,
    caption: String? = null,
    onNotOk: () -> Unit = {},
    sosSinceMillis: Long? = null,
    onSosShown: (SosState) -> Unit = {},
    helpConfirm: Int? = null,
    onHelpYes: () -> Unit = onHelp,
    onHelpNo: () -> Unit = {},
) {
    val mainLine = FaceText.main(fallCountdown, sos.text(), question, lastAnswer, visit.text(), online)
    // G1: the server's state is on the face now (a fall countdown would be drawn instead): say so once.
    val sosOnFace = fallCountdown == null && sos.serverName() != null && mainLine == sos.text()
    LaunchedEffect(sos, sosOnFace) { if (sosOnFace) onSosShown(sos) }
    val sosOpen = sos !is SosState.Idle && sos !is SosState.Closed
    WatchScreen {
        when {
            fallCountdown != null -> FallScreen(mainLine, fallCountdown, caption, onOk, onHelp)
            helpConfirm != null -> HelpConfirmScreen(helpConfirm, caption, onHelpYes, onHelpNo)
            sosOpen -> SosScreen(mainLine, sos, sosSinceMillis, caption, online, onOk, onHelp, onTalk, talking)
            question != null && reminderChoices.isNotEmpty() -> ReminderScreen(mainLine, caption, reminderChoices, onChoice, onHelp)
            question != null -> QuestionScreen(mainLine, caption, listening, onOk, onNotOk, onHelp, onHelpYes)
            else -> FaceScreen(mainLine, caption, listening, online, activityLine, onOk, onHelp, onTalk, talking, onUnpair, onAbout, onBloodOxygen)
        }
    }
}

/** The one line that is spoken as it changes: a question, the countdown, who is on the way. */
@Composable
private fun MainLine(mainLine: String) {
    Text(
        // The SOS line is the server's word, never the watch's guess (SosState.text).
        text = mainLine,
        fontSize = WatchTokens.TextTitle, textAlign = TextAlign.Center, color = WatchTokens.Text,
        // Read aloud by a screen reader as it changes: the question, the countdown, "help is on its way".
        modifier = Modifier.semantics { heading(); liveRegion = LiveRegionMode.Assertive },
    )
}

/**
 * What comes and goes while a screen is up: IRA's words as a caption, the listening and offline lines. Always drawn
 * UNDER I'm OK and Help, never between the main line and them: when it appeared above, it pushed the buttons
 * down as they were tapped, and in the emulator journey a tap meant for Help during a fall countdown landed on
 * I'm OK and stood the alert down (job 148847834597). A person aiming at Help as IRA starts to speak would do
 * the same. So the safety buttons never move while a screen is shown.
 */
@Composable
private fun Passing(mainLine: String, caption: String?, listening: Boolean = false, online: Boolean = true) {
    if (listening) Text("Listening…", fontSize = WatchTokens.TextBody, color = WatchTokens.Muted)
    if (!online) Text("Offline: saving for later", fontSize = WatchTokens.TextBody, color = WatchTokens.Warning)
    // IRA's words: never replaces the main line. Not a live region: the sentence is already being spoken,
    // so a screen reader would say it twice.
    FaceText.caption(caption, mainLine)?.let {
        Text(it, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Muted, maxLines = 4,
            modifier = Modifier.semantics { contentDescription = "IRA said: $it" })
    }
}

/** The quiet face: the one status line, then I'm OK, Help and Talk, all on screen; the time under them; rare things last. */
@Composable
private fun FaceScreen(
    mainLine: String, caption: String?, listening: Boolean, online: Boolean, activityLine: String?,
    onOk: () -> Unit, onHelp: () -> Unit, onTalk: () -> Unit, talking: Boolean, onUnpair: () -> Unit, onAbout: () -> Unit,
    onBloodOxygen: (() -> Unit)? = null,
) {
    var now by remember { mutableStateOf(java.time.LocalDateTime.now()) }
    LaunchedEffect(Unit) {
        while (true) { delay(FaceClock.millisToNextMinute(now)); now = java.time.LocalDateTime.now() }
    }
    MainLine(mainLine)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "I'm OK", description = "I'm OK. Answers the question, or says you are fine after a fall.",
        colour = WatchTokens.Ok, onClick = onOk, height = WatchTokens.BigTarget)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "Help", description = "Help. Tells your family and carers you need them now.",
        colour = WatchTokens.Sos, onClick = onHelp, height = WatchTokens.BigTarget)
    Passing(mainLine, caption, listening, online)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = if (talking) "Talking…" else "Talk to IRA", description = "Talk to IRA. Say anything; IRA listens and answers.",
        colour = WatchTokens.Notice, onClick = onTalk, enabled = !talking)
    // The time and date under the actions: on a 1.2" face a clock above them pushed Help off the screen.
    Spacer(Modifier.height(WatchTokens.Gap))
    Text(FaceClock.time(now) + " · " + FaceClock.date(now), fontSize = WatchTokens.TextClock, color = WatchTokens.Muted, textAlign = TextAlign.Center,
        // One spoken phrase for the clock and the date, so a screen reader does not read two fragments.
        modifier = Modifier.clearAndSetSemantics { contentDescription = FaceClock.spoken(now) })
    // The wearer's own activity estimate: only when nothing else is happening, and said to be an estimate.
    if (activityLine != null) Text(activityLine, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Muted)
    // Below the fold, and only when nothing is happening: unpairing is rare and deliberate.
    if (!talking) {
        // Only on a Galaxy Watch build that can measure it (D-142); every other watch shows nothing.
        if (onBloodOxygen != null) {
            Spacer(Modifier.height(WatchTokens.Gap))
            BigButton(label = "Blood oxygen", description = "Blood oxygen. Measures it now, as a wellness reading, not for medical use.",
                colour = WatchTokens.Grey, onClick = onBloodOxygen)
        }
        Spacer(Modifier.height(WatchTokens.EndPadding))
        BigButton(label = "Unpair watch…", description = "Unpair this watch. Asks before doing anything.", colour = WatchTokens.Grey, onClick = onUnpair)
        Spacer(Modifier.height(WatchTokens.Gap))
        BigButton(label = "About", description = "About. The open-source licences of the software on this watch.", colour = WatchTokens.Grey, onClick = onAbout)
    }
}

/**
 * Keeps the screen awake while a screen that needs an answer is up: the fall countdown, a Help request, a
 * check-in question and a reminder. The watch otherwise dims to the watch face after a few seconds, and
 * the wearer would not see "Did you fall? Help in 25 s" or who is coming (Play's Wear OS quality
 * guidance asks the same of a screen that stays up during an ongoing activity). Cleared when the screen
 * goes, so the home face dims as usual and the battery is not spent on it.
 */
@Composable
private fun KeepAwake() {
    val view = LocalView.current
    DisposableEffect(view) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }
}

/** A fall countdown: the question with its seconds, I'm OK as the tallest button, Help under it, both on screen. */
@Composable
private fun FallScreen(mainLine: String, secondsLeft: Int, caption: String?, onOk: () -> Unit, onHelp: () -> Unit) {
    KeepAwake()
    // No separate big number: the main line already says "Help in N s", and a 72 sp number above it
    // pushed I'm OK and Help off a 1.2" face. Both buttons are on screen for the whole countdown.
    MainLine(mainLine)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "I'm OK", description = "I'm OK. Answers the question, or says you are fine after a fall.",
        colour = WatchTokens.Ok, onClick = onOk, height = WatchTokens.FallOkTarget)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "Help", description = "Help. Tells your family and carers you need them now.", colour = WatchTokens.Sos, onClick = onHelp)
    Passing(mainLine, caption)
}

/**
 * "Do you need help?" after the Help button (R10, D-169): Yes, the tallest button, then No under it. No answer
 * sends at the end of the seconds shown; a No in the first moment is ignored (HelpConfirm.NO_GUARD_MS), so a
 * tap still meant for Help never lands as "I'm fine".
 */
@Composable
private fun HelpConfirmScreen(secondsLeft: Int, caption: String?, onYes: () -> Unit, onNo: () -> Unit) {
    KeepAwake()
    val line = care.ira.watch.checkin.HelpConfirm.screenLine(secondsLeft)
    MainLine(line)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "Yes, send help", description = "Yes, send help. Tells your family and carers you need them now.",
        colour = WatchTokens.Sos, onClick = onYes, height = WatchTokens.BigTarget)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "No, I'm fine", description = "No, I'm fine. Nothing is sent.", colour = WatchTokens.Grey, onClick = onNo)
    Passing(line, caption)
}

/** A Help request: the server's word on who is coming, since when, and what happens next. */
@Composable
private fun SosScreen(
    mainLine: String, sos: SosState, sinceMillis: Long?, caption: String?, online: Boolean,
    onOk: () -> Unit, onHelp: () -> Unit, onTalk: () -> Unit, talking: Boolean,
) {
    KeepAwake()
    MainLine(mainLine)
    Spacer(Modifier.height(WatchTokens.Gap))
    // I'm OK never cancels a Help request (OkWithoutQuestion): it answers a question, or says thank you.
    BigButton(label = "I'm OK", description = "I'm OK. Answers the question, or says you are fine after a fall.",
        colour = WatchTokens.Ok, onClick = onOk, height = WatchTokens.BigTarget)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "Help", description = "Help. Tells your family and carers you need them now.", colour = WatchTokens.Sos, onClick = onHelp)
    Passing(mainLine, caption, online = online)
    // What happens next and since when, under the two buttons, so neither is ever pushed off the screen.
    SosWords.detail(sos)?.let { Text(it, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Text) }
    SosWords.since(sinceMillis)?.let { Text(it, fontSize = WatchTokens.TextBody, textAlign = TextAlign.Center, color = WatchTokens.Muted) }
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = if (talking) "Talking…" else "Talk to IRA", description = "Talk to IRA. Say anything; IRA listens and answers.",
        colour = WatchTokens.Notice, onClick = onTalk, enabled = !talking)
}

/** A check-in question, read aloud by the service: I'm OK, or Not OK, which first asks whether help is wanted. */
@Composable
private fun QuestionScreen(mainLine: String, caption: String?, listening: Boolean, onOk: () -> Unit, onNotOk: () -> Unit, onHelp: () -> Unit,
                           onHelpYes: () -> Unit = onHelp) {
    KeepAwake()
    var asking by remember(mainLine) { mutableStateOf(false) }
    if (asking) {
        Text(NotOk.ASK, fontSize = WatchTokens.TextTitle, textAlign = TextAlign.Center, color = WatchTokens.Text,
            modifier = Modifier.semantics { heading(); liveRegion = LiveRegionMode.Assertive })
        Spacer(Modifier.height(WatchTokens.Gap))
        // Already asked here: sent at once, never asked "Do you need help?" a second time (R10).
        BigButton(label = "Yes, send help", description = "Yes, send help. Tells your family and carers you need them now.",
            colour = WatchTokens.Sos, onClick = onHelpYes, height = WatchTokens.BigTarget)
        Spacer(Modifier.height(WatchTokens.Gap))
        BigButton(label = "No, but I'm not OK", description = "No help, but I am not OK. Your family will see it.",
            colour = WatchTokens.Urgent, onClick = { asking = false; onNotOk() }, height = WatchTokens.BigTarget)
        Spacer(Modifier.height(WatchTokens.Gap))
        BigButton(label = "Back", description = "Back to the question.", colour = WatchTokens.Grey, onClick = { asking = false })
        return
    }
    MainLine(mainLine)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "I'm OK", description = "I'm OK. Answers the question, or says you are fine after a fall.",
        colour = WatchTokens.Ok, onClick = onOk, height = WatchTokens.BigTarget)
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "Not OK", description = "Not OK. IRA then asks whether you want help.", colour = WatchTokens.Urgent, onClick = { asking = true })
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "Help", description = "Help. Tells your family and carers you need them now.", colour = WatchTokens.Sos, onClick = onHelp)
    Passing(mainLine, caption, listening)
}

/** A reminder: its own buttons in place of I'm OK (ReminderButtons). Help stays below. */
@Composable
private fun ReminderScreen(mainLine: String, caption: String?, choices: List<ReminderChoice>, onChoice: (ReminderChoice) -> Unit, onHelp: () -> Unit) {
    KeepAwake()
    MainLine(mainLine)
    Spacer(Modifier.height(WatchTokens.Gap))
    choices.forEachIndexed { i, choice ->
        if (i > 0) Spacer(Modifier.height(WatchTokens.Gap))
        BigButton(
            label = choice.label, description = choice.description,
            colour = when (choice) { ReminderChoice.DONE -> WatchTokens.Ok; ReminderChoice.LATER -> WatchTokens.Notice; ReminderChoice.SKIP -> WatchTokens.Grey },
            onClick = { onChoice(choice) }, height = if (choice == ReminderChoice.DONE) WatchTokens.BigTarget else WatchTokens.Target,
        )
    }
    Spacer(Modifier.height(WatchTokens.Gap))
    BigButton(label = "Help", description = "Help. Tells your family and carers you need them now.", colour = WatchTokens.Sos, onClick = onHelp)
    Passing(mainLine, caption)
}
