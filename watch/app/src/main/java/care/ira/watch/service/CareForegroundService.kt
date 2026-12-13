package care.ira.watch.service

import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import androidx.core.app.NotificationCompat
import androidx.lifecycle.LifecycleService
import androidx.lifecycle.lifecycleScope
import care.ira.watch.CareApplication
import care.ira.watch.R
import care.ira.watch.api.ApiOutcome
import care.ira.watch.api.CareApi
import care.ira.watch.api.CheckinAnswer
import care.ira.watch.api.HelpRequest
import care.ira.watch.outbox.FallOutbox
import care.ira.watch.outbox.Outbox
import care.ira.watch.outbox.OkWithoutQuestion
import care.ira.watch.outbox.SosState
import care.ira.watch.queue.WearerWindow
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import care.ira.watch.checkin.CheckinController
import care.ira.watch.checkin.CheckinDue
import care.ira.watch.checkin.FallCountdown
import care.ira.watch.checkin.HelpConfirm
import care.ira.watch.checkin.PendingHelp
import care.ira.watch.checkin.SosTestWords
import care.ira.watch.core.WearEvents
import care.ira.watch.checkin.ReminderButtons
import care.ira.watch.checkin.NotOk
import care.ira.watch.checkin.ReminderChoice
import care.ira.watch.sensors.FallConfirmation
import care.ira.watch.sensors.FallDetector
import care.ira.watch.sensors.FallEvent
import care.ira.watch.sensors.FallInjection
import care.ira.watch.sensors.FallSettings
import care.ira.watch.sensors.ReadingKinds
import care.ira.watch.ui.MainActivity
import care.ira.watch.voice.HeardInjection
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * IRA, all day. A foreground service of type `health` that:
 *
 *  * collects readings from the sensor source into the offline queue;
 *  * every `POLL_MS` asks the backend whether a check-in is due, speaks it,
 *    listens for the answer, repeats it louder with vibration, and reports the
 *    answer or the miss (the timings are the backend's; see CheckinController);
 *  * syncs the queue after every check-in and whenever it wakes.
 *
 * The screen (MainActivity) talks to it through `CareDependencies.status` and
 * the two intents below, so "I'm OK" and "Help" work with the app in the
 * foreground or not.
 */
class CareForegroundService : LifecycleService() {
    private lateinit var deps: CareDependencies
    private lateinit var controller: CheckinController
    private lateinit var fallCountdown: FallCountdown
    /** "Do you need help?" after the Help button (R10, D-169); its own timer, so the deadline is never late. */
    private lateinit var helpConfirm: HelpConfirm
    private var confirmTimer: Job? = null
    private val timerLock = Any()
    private var loop: Job? = null
    private var listening: Job? = null
    private val json = Json { explicitNulls = false }

    override fun onCreate() {
        super.onCreate()
        WearEvents.record(WearEvents.SERVICE_STARTED)
        deps = CareDependencies.get(this)
        controller = CheckinController(deps.clock)
        fallCountdown = FallCountdown(deps.clock)
        helpConfirm = HelpConfirm(deps.clock, PendingHelp(java.io.File(filesDir, PendingHelp.FILE_NAME)))
        // A failed send wakes the drain when its back-off ends (C-20.b), one wait at a time.
        deps.onRetryAt = { at -> scheduleRetry(at) }
        startForeground(NOTIFICATION_ID, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH)
        lifecycleScope.launch(Dispatchers.IO) { collectReadings() }
        lifecycleScope.launch(Dispatchers.IO) { watchForFalls() }
        // A synthetic fall (FallInjection; fed only by the debug build's synthetic-fall receiver)
        // goes down the same path as a detector's event from here on.
        lifecycleScope.launch(Dispatchers.IO) { FallInjection.events.collect { onSuspectedFall(it) } }
        // Words "heard" (HeardInjection; fed only by the debug build's spoken-answer receiver) go where the
        // recogniser's result goes: during a countdown as in listenDuringFall, and to an open check-in as in
        // startListening (D1.a on the emulator, which has no speech in its microphone).
        lifecycleScope.launch(Dispatchers.IO) { HeardInjection.events.collect { heardInjected(it) } }
        deps.activity?.let { monitor ->
            lifecycleScope.launch(Dispatchers.Default) { watchActivity(monitor) }
        }
        lifecycleScope.launch(Dispatchers.IO) { followSosState() }
        loop = lifecycleScope.launch(Dispatchers.IO) { mainLoop() }
        // A Help press whose "Do you need help?" was cut short by the process dying is sent now: no answer sends.
        lifecycleScope.launch(Dispatchers.IO) { performConfirm(helpConfirm.recover()) }
        // Anything still in the outbox from before a restart or a reboot goes first.
        deps.status.value = deps.status.value.copy(urgentPending = deps.outbox.size())
        if (deps.outbox.size() > 0) lifecycleScope.launch(Dispatchers.IO) { syncNow() }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        when (intent?.action) {
            ACTION_OK -> lifecycleScope.launch(Dispatchers.IO) {
                when {
                    fallCountdown.state is FallCountdown.State.Counting -> performFall(fallCountdown.okPressed())
                    controller.openCheckinId() != null -> perform(controller.answered("", "button"))
                    // No question open: say so, rather than nothing (OkWithoutQuestion).
                    else -> deps.speaker.speak(OkWithoutQuestion.line(deps.status.value.sos), louder = false)
                }
            }
            ACTION_NOT_OK -> lifecycleScope.launch(Dispatchers.IO) {
                // "Not OK" and then "no help" on a question (NotOk): the words go as the answer, via the
                // button, and the server reads them. Never during a fall countdown, whose own buttons rule.
                if (fallCountdown.state !is FallCountdown.State.Counting && controller.openCheckinId() != null) {
                    perform(controller.answered(NotOk.WORDS, "button"))
                    deps.speaker.speak(NotOk.LINE, louder = false)
                }
            }
            ACTION_REMINDER -> lifecycleScope.launch(Dispatchers.IO) {
                // A reminder's button: never while a fall countdown runs (that screen shows "I'm OK").
                val choice = ReminderChoice.entries.firstOrNull { it.wire == intent.getStringExtra(EXTRA_CHOICE) }
                if (choice != null && fallCountdown.state !is FallCountdown.State.Counting) perform(controller.chose(choice))
            }
            ACTION_HELP -> lifecycleScope.launch(Dispatchers.IO) {
                if (fallCountdown.state is FallCountdown.State.Counting) performFall(fallCountdown.helpPressed())
                else helpButton()
            }
            // "Yes, send help": on the "Do you need help?" screen, or on the Not OK screen, which has already asked.
            ACTION_HELP_YES -> lifecycleScope.launch(Dispatchers.IO) {
                when {
                    helpConfirm.state is HelpConfirm.State.Asking -> performConfirm(helpConfirm.yesPressed())
                    fallCountdown.state is FallCountdown.State.Counting -> performFall(fallCountdown.helpPressed())
                    else -> perform(listOf(CheckinController.Action.RequestHelp(HelpConfirm.VIA_BUTTON)))
                }
            }
            ACTION_HELP_NO -> lifecycleScope.launch(Dispatchers.IO) { performConfirm(helpConfirm.noPressed()) }
            ACTION_SYNC -> lifecycleScope.launch(Dispatchers.IO) { syncNow() }
            ACTION_TALK -> lifecycleScope.launch(Dispatchers.IO) { talk() }
        }
        return START_STICKY
    }

    /**
     * Every sample is queued with its own sample time. A heart rate outside the
     * carer's range (held on the watch from `/devices/me`) is uploaded at once,
     * not at the next interval: the server's two-in-a-row rule then decides.
     */
    private suspend fun collectReadings() {
        deps.sensors.readings().onEach { reading ->
            if (reading.kind == ReadingKinds.ON_WRIST) deps.lastOnWrist = reading.value >= 0.5
            deps.queue.append(WearerWindow.keep(listOf(reading), deps.pairing.pairedAtMillis))
            deps.status.value = deps.status.value.copy(queued = deps.queue.size())
            if (reading.kind == ReadingKinds.HEART_RATE && deps.readingSettings.outOfRange(reading.value)) syncNow()
        }.collect()
    }

    /**
     * The server pushes the SOS state (received, "[Name] is on the way",
     * "[Name] has arrived", closed) over a held connection; the watch reconnects
     * when it closes, and backs off while offline.
     */
    private suspend fun followSosState() {
        var wait = 2_000L
        while (currentCoroutineIsActive()) {
            if (!deps.pairing.isPaired) { delay(POLL_MS); continue }
            deps.onCarerArrived = { id -> vibrate(); if (id != null) deps.api.acknowledgeVisit(id) }
            when (val out = deps.channel.run { deps.applyServerSos(it) }) {
                is ApiOutcome.Ok -> wait = 2_000L
                is ApiOutcome.Unauthorised -> deps.onUnauthorised()
                is ApiOutcome.Offline, is ApiOutcome.Failed -> { deps.status.value = deps.status.value.copy(online = out !is ApiOutcome.Offline); wait = minOf(wait * 2, 60_000L) }
            }
            delay(wait)
        }
    }

    /**
     * The fall detector runs on the accelerometer with the carer's thresholds.
     * Off when the carer turned it off. A suspected fall starts the countdown:
     * vibrate, ask, big buttons; the server is told at once and keeps its own
     * deadline.
     */
    private suspend fun watchForFalls() {
        var configured = fallSettings()
        var detector = newFallDetector(configured)
        val confirmation = FallConfirmation()
        var pending: FallEvent.SuspectedFall? = null
        val knocks = care.ira.watch.sensors.OffWristImpact()
        deps.accelerometer.samples().onEach { sample ->
            // R12 (D-155): a hard knock while the watch is known to be off the wrist is a device event, never a
            // fall; it is reported whether or not fall detection is on, so somebody checks the watch still works.
            knocks.feed(sample, deps.lastOnWrist)?.let { reportKnock(it) }
            val wanted = fallSettings()
            if (wanted != configured) { configured = wanted; detector = newFallDetector(wanted) }
            if (!deps.fallSettings.enabled) return@onEach
            confirmation.add(sample)
            detector.onWrist = deps.lastOnWrist
            when (val event = detector.feed(sample)) {
                is FallEvent.SuspectedFall -> {
                    // With the confirmation stage on, the question waits until the seconds after
                    // the impact have been seen; otherwise, as before, it is asked at once.
                    if (deps.fallSettings.confirmBeforeAsking) pending = pending ?: event else onSuspectedFall(event)
                }
                else -> {}
            }
            val held = pending
            if (held != null && confirmation.ready(held.impactAtMillis, sample.atMillis)) {
                pending = null
                val decision = confirmation.decide(held.impactAtMillis)
                deps.lastFallConfirmation = decision
                if (decision.confirm) onSuspectedFall(held)
            }
        }.collect()
    }

    /** R12: the knock goes to the server through the outbox, under a key from its time, so a retry is the same event. */
    private fun reportKnock(event: care.ira.watch.sensors.OffWristImpact.Event) {
        val body = kotlinx.serialization.json.Json.encodeToString(care.ira.watch.api.ImpactOffWrist.serializer(),
            care.ira.watch.api.ImpactOffWrist(event.peakG, java.time.Instant.ofEpochMilli(event.atMillis).toString()))
        deps.outbox.enqueue(care.ira.watch.outbox.Outbox.KIND_IMPACT_OFF_WRIST, care.ira.watch.api.CareApi.PATH_IMPACT_OFF_WRIST,
            body, care.ira.watch.sensors.OffWristImpact.key(event))
    }

    /**
     * A suspected fall, from a detector or injected (FallInjection): the countdown starts, or the
     * detection joins the countdown already running. The impact time lets the countdown tell the
     * same impact seen twice from a separate detection; a separate one during a countdown is never
     * dropped (D-092). Nothing happens while the carer has fall detection off.
     */
    private suspend fun onSuspectedFall(event: FallEvent.SuspectedFall) {
        if (!deps.fallSettings.enabled) return
        performFall(fallCountdown.suspectedFall(event.peakG, event.stillForSeconds, deps.fallSettings.countdownS, event.impactAtMillis))
    }

    /**
     * IRA Care Activity on the watch's own motion: the accelerometer (shared with the fall
     * detector's source) and the gyroscope, classified every 10 s. Each window goes to
     * ActivitySharing, which keeps the wearer's "today" line and closes hourly summaries;
     * those are sent only under the person's activity-sharing consent. Nothing alerts on it.
     */
    private suspend fun watchActivity(monitor: care.ira.watch.activity.ActivityMonitor) = kotlinx.coroutines.coroutineScope {
        deps.activitySharing?.let { sharing ->
            monitor.onWindow = { w ->
                sharing.onWindow(w)
                val line = care.ira.watch.activity.ActivityWearerText.line(sharing.today.activeMinutes(w.endMillis))
                if (line != deps.status.value.activityLine) deps.status.value = deps.status.value.copy(activityLine = line)
            }
        }
        launch {
            deps.accelerometer.samples().onEach { s ->
                monitor.onWrist = deps.lastOnWrist
                monitor.feedAccelG(s.atMillis, s.x, s.y, s.z)
            }.collect()
        }
        launch { deps.gyroscope.samples().onEach { s -> monitor.feedGyro(s.atMillis, s.x, s.y, s.z) }.collect() }
    }

    /** The trained model behind the detector interface when the build carries it; the rules alone otherwise. */
    private fun newFallDetector(settings: FallSettings): FallDetecting {
        val model = deps.fallModel ?: return RuleOnly(FallDetector(settings))
        if (model.second.mode == care.ira.watch.sensors.FallModelSpec.MODE_RECOVER) {
            return Recovering(care.ira.watch.sensors.RecoveringFallDetector(settings, model.second, model.first))
        }
        return ModelBacked(care.ira.watch.sensors.ModelFallDetector(settings, model.second, model.first))
    }

    private interface FallDetecting { var onWrist: Boolean?; fun feed(sample: care.ira.watch.sensors.AccelSample): FallEvent? }
    private class RuleOnly(private val d: FallDetector) : FallDetecting {
        override var onWrist: Boolean? get() = d.onWrist; set(v) { d.onWrist = v }
        override fun feed(sample: care.ira.watch.sensors.AccelSample) = d.feed(sample)
    }
    private class ModelBacked(private val d: care.ira.watch.sensors.ModelFallDetector) : FallDetecting {
        override var onWrist: Boolean? get() = d.onWrist; set(v) { d.onWrist = v }
        override fun feed(sample: care.ira.watch.sensors.AccelSample) = d.feed(sample)
    }
    private class Recovering(private val d: care.ira.watch.sensors.RecoveringFallDetector) : FallDetecting {
        override var onWrist: Boolean? get() = d.onWrist; set(v) { d.onWrist = v }
        override fun feed(sample: care.ira.watch.sensors.AccelSample) = d.feed(sample)
    }

    private fun fallSettings(): FallSettings = deps.fallSettings.let {
        FallSettings(impactG = it.impactG, stillSeconds = it.stillSeconds, stillThresholdG = it.stillThresholdG)
    }

    private suspend fun performFall(actions: List<FallCountdown.Action>) {
        for (action in actions) {
            when (action) {
                FallCountdown.Action.Vibrate -> vibrate()
                is FallCountdown.Action.Speak -> deps.speaker.speak(action.text, louder = true)
                is FallCountdown.Action.ReportFallStarted -> {
                    WearEvents.record(WearEvents.SUSPECTED_FALL)
                    // Through the outbox: it reaches the server even if the link is down right now.
                    // Keyed by the incident (FallOutbox): a later detection attaches to the same alert.
                    FallOutbox.started(deps.outbox, action)
                    deps.status.value = deps.status.value.withSos(SosState.Sending, deps.clock.nowMillis()).copy(urgentPending = deps.outbox.size())
                    deps.sync.drainOutbox()
                }
                is FallCountdown.Action.ReportFallOk -> {
                    WearEvents.record(WearEvents.COUNTDOWN_CANCELLED)
                    FallOutbox.ok(deps.outbox, action)
                    deps.status.value = deps.status.value.withSos(SosState.Idle, deps.clock.nowMillis()).copy(urgentPending = deps.outbox.size())
                    deps.sync.drainOutbox()
                    // Not when a later detection means the person is being asked again (D-092).
                    if (fallCountdown.state !is FallCountdown.State.Counting) deps.speaker.speak("Good. I will leave you be.", louder = false)
                }
                is FallCountdown.Action.RequestHelp -> {
                    WearEvents.record(WearEvents.FALL_ESCALATED)
                    perform(listOf(CheckinController.Action.RequestHelp("fall", action.incidentId)))
                }
            }
        }
        deps.status.value = deps.status.value.copy(fallCountdown = fallCountdown.secondsLeft)
    }

    private suspend fun mainLoop() {
        var lastPoll = 0L
        var lastUpload = 0L
        while (currentCoroutineIsActive()) {
            if (!deps.pairing.isPaired) { delay(POLL_MS); continue }
            val now = deps.clock.nowMillis()
            // Ordinary readings go up every `reading_upload_interval_s` (60 s by default, the carer's setting).
            if (now - lastUpload >= deps.readingSettings.uploadIntervalS * 1000L) { lastUpload = now; syncNow() }
            controller.configure(deps.profile.repeatAfterS, deps.profile.repeats)
            if (fallCountdown.state is FallCountdown.State.Counting) {
                performFall(fallCountdown.tick())
                listenDuringFall()
            }
            perform(controller.tick())
            // R16 (D-170): Help or a fall start still in the outbox past `fallback_after_s` goes to the
            // fallback channel too (log-only in every build); the outbox keeps retrying either way.
            runCatching { deps.fallback.consider(deps.outbox.pending()) }.getOrNull()?.let { WearEvents.record(WearEvents.FALLBACK_HANDED) }
            if (controller.openCheckinId() == null && now - lastPoll >= POLL_MS) {
                lastPoll = now
                when (val due = deps.api.dueCheckin()) {
                    is ApiOutcome.Ok -> {
                        deps.status.value = deps.status.value.copy(online = true)
                        // An answer still on its way (outbox) leaves the server offering the same check-in:
                        // the person has answered it, so it is not put back on the face (CheckinDue). If the
                        // outbox cannot be read, the question is asked as before: never dropped for that.
                        val settled = runCatching { deps.outbox.pending().map { p -> p.path } }.getOrDefault(emptyList())
                        due.value?.takeUnless { CheckinDue.settledOnWatch(settled, it.id) }
                            ?.let { perform(controller.ask(it.id, it.questionText, it.safety, ReminderButtons.reminderKindOf(it), it.questionKind)) }
                    }
                    is ApiOutcome.Unauthorised -> deps.onUnauthorised()
                    is ApiOutcome.Offline -> deps.status.value = deps.status.value.copy(online = false)
                    is ApiOutcome.Failed -> {}
                }
            }
            delay(TICK_MS)
        }
    }

    private suspend fun currentCoroutineIsActive(): Boolean = kotlinx.coroutines.currentCoroutineContext().isActive

    private suspend fun perform(actions: List<CheckinController.Action>) {
        for (action in actions) {
            when (action) {
                is CheckinController.Action.Speak -> {
                    deps.status.value = deps.status.value.copy(question = action.text, reminderKind = controller.openReminderKind())
                    // Voice off in the person's profile: the words stay on the screen; a louder (safety) question is still spoken.
                    if (deps.profile.voice || action.louder) deps.speaker.speak(action.text, action.louder)
                }
                CheckinController.Action.Vibrate -> if (deps.profile.vibration) vibrate()
                CheckinController.Action.Listen -> startListening()
                is CheckinController.Action.ReportRepeated -> deps.api.repeated(action.checkinId)
                is CheckinController.Action.ReportAnswer -> {
                    listening?.cancel()
                    // Answers are urgent too (an "I'm OK" to a safety question stops an SOS): outbox, then sync.
                    // A reminder's button goes the same way, with its own idempotency key: never lost offline.
                    deps.outbox.enqueue(Outbox.KIND_ANSWER, CareApi.pathAnswer(action.checkinId),
                        json.encodeToString(CheckinAnswer(action.text, action.via, action.choice)))
                    val label = if (action.choice == SosTestWords.CHOICE) SosTestWords.PRESSED_LABEL
                        else ReminderChoice.entries.firstOrNull { it.wire == action.choice }?.label
                    deps.status.value = deps.status.value.copy(question = null, listening = false, reminderKind = null,
                        lastAnswer = label ?: action.text.ifBlank { getString(R.string.im_ok) }, urgentPending = deps.outbox.size())
                    controller.reset()
                    syncNow()
                    clearThankYouLater()
                }
                is CheckinController.Action.ReportMissed -> {
                    listening?.cancel()
                    deps.outbox.enqueue(Outbox.KIND_MISSED, CareApi.pathMissed(action.checkinId), "{}")
                    deps.status.value = deps.status.value.copy(question = null, listening = false, reminderKind = null,
                        urgentPending = deps.outbox.size())
                    controller.reset()
                    syncNow()   // the server's sensor check needs the latest readings
                }
                is CheckinController.Action.RequestHelp -> {
                    if (action.via != "fall") WearEvents.record(WearEvents.HELP_PRESSED)
                    // Written to the outbox first, so a kill or a reboot cannot lose it; then
                    // the person is told the truth: it is being sent, not that help is coming.
                    // Nothing slow comes before the outbox: a location fix waits at most
                    // HELP_FIX_MS (null then: the server says "location unknown", never guesses),
                    // and IRA speaks only after the request is written down and being sent.
                    // Speaking first let a slow or stuck speech engine hold the request back.
                    deps.status.value = deps.status.value.withSos(SosState.Sending, deps.clock.nowMillis())
                    val fix = deps.location.currentFix(HELP_FIX_MS)
                    // A fall incident's Help is keyed by the incident, so it is queued and opened once.
                    if (action.incidentId != null) FallOutbox.help(deps.outbox, action.incidentId, action.via, fix)
                    else deps.outbox.enqueue(Outbox.KIND_HELP, CareApi.PATH_HELP, json.encodeToString(HelpRequest(via = action.via, location = fix)))
                    deps.status.value = deps.status.value.copy(urgentPending = deps.outbox.size())
                    deps.sync.drainOutbox()
                    // No position in HELP_FIX_MS (a GPS fix from cold can take a minute): keep looking, and
                    // send it to the open SOS when it comes, through the outbox so it survives no connection.
                    if (fix == null) sendLateFix()
                    deps.speaker.speak("Sending your request for help. Stay where you are.", louder = true)
                    deps.status.value.sos.text()?.let { deps.speaker.speak(it, louder = true) }
                }
                CheckinController.Action.TestPassed -> deps.speaker.speak(SosTestWords.PASSED, louder = false)
                CheckinController.Action.Nothing -> {}
            }
        }
    }

    /**
     * The Help button, with no fall countdown running. During the Help-button test the press answers the test
     * (CheckinController). Otherwise it goes through "Do you need help?" for the person's window (R10), except
     * while a Help request or a fall SOS is already open: then it is sent at once, as before.
     */
    private suspend fun helpButton() {
        for (action in controller.helpPressed()) {
            if (action is CheckinController.Action.RequestHelp && action.via == HelpConfirm.VIA_BUTTON) {
                val sos = deps.status.value.sos
                val window = if (sos !is SosState.Idle && sos !is SosState.Closed) 0 else deps.helpSettings.confirmS
                performConfirm(helpConfirm.helpPressed(action.via, window))
            } else perform(listOf(action))
        }
    }

    private suspend fun performConfirm(actions: List<HelpConfirm.Action>) {
        // The screen first: speaking the question takes seconds, and the buttons must be there while it does.
        showConfirm()
        ensureConfirmTimer()
        for (action in actions) {
            when (action) {
                HelpConfirm.Action.Vibrate -> vibrate()
                is HelpConfirm.Action.Speak -> deps.speaker.speak(action.text, louder = true)
                is HelpConfirm.Action.Send -> { showConfirm(); perform(listOf(CheckinController.Action.RequestHelp(action.via))) }
                is HelpConfirm.Action.Cancelled -> {
                    WearEvents.record(WearEvents.HELP_CANCELLED)
                    // Through the outbox, like every urgent event: the carers see the No even if the link is down now.
                    deps.outbox.enqueue(Outbox.KIND_HELP_CANCELLED, CareApi.PATH_HELP_CANCELLED, json.encodeToString(
                        care.ira.watch.api.HelpCancelled(java.time.Instant.ofEpochMilli(action.atMillis).toString(), action.windowS)))
                    showConfirm()
                    deps.status.value = deps.status.value.copy(urgentPending = deps.outbox.size())
                    deps.sync.drainOutbox()
                }
            }
        }
        showConfirm()
    }

    private fun showConfirm() {
        val left = helpConfirm.secondsLeft
        if (deps.status.value.helpConfirm != left) deps.status.value = deps.status.value.copy(helpConfirm = left)
    }

    /** One timer at a time while the question is open; it sends at the deadline even if the main loop is busy. */
    private fun ensureConfirmTimer() {
        synchronized(timerLock) {
            if (helpConfirm.state !is HelpConfirm.State.Asking || confirmTimer != null) return
            confirmTimer = lifecycleScope.launch(Dispatchers.IO) {
                while (true) {
                    delay(CONFIRM_TICK_MS)
                    val due = helpConfirm.tick()
                    showConfirm()
                    if (due.isNotEmpty()) performConfirm(due)
                    val stop = synchronized(timerLock) {
                        if (helpConfirm.state !is HelpConfirm.State.Asking) { confirmTimer = null; true } else false
                    }
                    if (stop) break
                }
                showConfirm()
            }
        }
    }

    /**
     * Talk to IRA: listen, send the words, speak each sentence as the server
     * streams it. A call action is spoken (the phone dials; the watch does not).
     * A safety-check action means IRA wants to ask "are you OK?" right now.
     */
    private suspend fun talk() {
        if (controller.openCheckinId() != null || fallCountdown.state is FallCountdown.State.Counting) return
        deps.speaker.speak("I'm listening.", louder = false)
        deps.status.value = deps.status.value.copy(listening = true, talking = true)
        val result = deps.listener.hear(LISTEN_MS, allowScreen = true)
        val heard = result.text
        deps.status.value = deps.status.value.copy(listening = false)
        if (heard.isNullOrBlank()) {
            // Spoken, and shown on the face as a caption (CaptioningSpeaker), so the reason is seen too.
            deps.recordTalkFailure(result.why)
            deps.speaker.speak(care.ira.watch.voice.TalkWords.notHeard(result.why), louder = false)
            deps.status.value = deps.status.value.copy(talking = false)
            return
        }
        // Safety audit R5 (D-160): the watch reads the words too. With the server reachable the server's rules decide;
        // when it cannot be reached, or fails, a call for help in the words is not lost with the reply.
        val localHelp = care.ira.watch.voice.TalkHelp.looksLikeHelp(heard)
        when (val out = deps.api.talk(heard) { sentence ->
            deps.status.value = deps.status.value.copy(question = sentence)
            kotlinx.coroutines.runBlocking { deps.speaker.speak(sentence, louder = false) }
        }) {
            is ApiOutcome.Ok -> {
                val kind = (out.value.action?.get("kind") as? kotlinx.serialization.json.JsonPrimitive)?.content
                if (kind == "safety_check") {
                    when (val due = deps.api.dueCheckin()) {
                        is ApiOutcome.Ok -> due.value?.let { perform(controller.ask(it.id, it.questionText, it.safety, ReminderButtons.reminderKindOf(it), it.questionKind)) }
                        else -> {}
                    }
                }
            }
            is ApiOutcome.Offline ->
                if (localHelp) helpHeardWithoutTheServer() else deps.speaker.speak("I can't reach anyone right now. I'll keep trying.", louder = false)
            is ApiOutcome.Unauthorised -> { if (localHelp) helpHeardWithoutTheServer(); deps.onUnauthorised() }
            is ApiOutcome.Failed ->
                if (localHelp) helpHeardWithoutTheServer() else deps.speaker.speak("Something went wrong. Let's try again later.", louder = false)
        }
        deps.status.value = deps.status.value.copy(talking = false, question = null)
    }

    /**
     * The server could not read the words, but the watch heard a call for help in them (TalkHelp, R5). The help
     * request goes through the outbox exactly as the Help button's does, so a dead connection cannot lose it, and
     * the person is told the truth: it is being sent, not that help is coming.
     */
    private suspend fun helpHeardWithoutTheServer() {
        deps.speaker.speak(care.ira.watch.voice.TalkHelp.HEARD_WITHOUT_SERVER, louder = true)
        perform(listOf(CheckinController.Action.RequestHelp("voice")))
    }

    /** During a fall countdown the watch also listens: "I'm OK" ends it, "help" asks now (care/personal, phase 7). */
    private fun listenDuringFall() {
        if (listening?.isActive == true) return
        listening = lifecycleScope.launch(Dispatchers.IO) {
            heardDuringFall(deps.listener.listen(FALL_LISTEN_MS))
        }
    }

    /** What was heard during a fall countdown, from the recogniser (or, in a debug build, injected). */
    private suspend fun heardDuringFall(heard: String?) {
        if (fallCountdown.state is FallCountdown.State.Counting) performFall(fallCountdown.heard(heard))
    }

    /** Injected words: the countdown first, as a fall outranks a question; otherwise an open check-in, exactly as
     *  startListening hands over the recogniser's result. Nothing open: dropped. */
    private suspend fun heardInjected(heard: String) {
        when {
            fallCountdown.state is FallCountdown.State.Counting -> heardDuringFall(heard)
            controller.openCheckinId() != null -> perform(controller.answered(heard, "voice"))
        }
    }

    private fun startListening() {
        listening?.cancel()
        listening = lifecycleScope.launch(Dispatchers.IO) {
            deps.status.value = deps.status.value.copy(listening = true)
            val heard = deps.listener.listen(LISTEN_MS)
            deps.status.value = deps.status.value.copy(listening = false)
            if (!heard.isNullOrBlank()) perform(controller.answered(heard, "voice"))
        }
    }

    private suspend fun syncNow() = withContext(Dispatchers.IO) {
        deps.sensors.snapshot().takeIf { it.isNotEmpty() }?.let { deps.queue.append(WearerWindow.keep(it, deps.pairing.pairedAtMillis)) }
        val result = deps.sync.syncOnce()
        deps.status.value = deps.status.value.copy(queued = deps.queue.size(), online = result != SyncResult.Offline)
    }

    private fun vibrate() = deps.haptics.pattern()

    private fun notification(): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CareApplication.CHANNEL_ID)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(getString(R.string.notification_text))
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setOngoing(true)
            .setContentIntent(open)
            .build()
    }

    override fun onDestroy() {
        loop?.cancel()
        listening?.cancel()
        deps.speaker.shutdown()
        deps.listener.shutdown()
        super.onDestroy()
    }

    private var retry: Job? = null

    /** Drain the outbox at `atMillis` (wall clock); a later failure schedules the next one. A wait longer
     *  than the longest back-off (the clock was moved) is cut to it, so Help is never held by a clock change. */
    private fun scheduleRetry(atMillis: Long) {
        retry?.cancel()
        val waitMs = (atMillis - deps.clock.nowMillis()).coerceIn(0L, RETRY_WAIT_CAP_MS)
        retry = lifecycleScope.launch(Dispatchers.IO) {
            delay(waitMs)
            deps.sync.drainOutbox()
            deps.status.value = deps.status.value.copy(urgentPending = deps.outbox.size())
        }
    }

    private var thankYou: Job? = null
    private var lateFix: Job? = null

    /** The position that comes after a Help request sent without one (POST /devices/me/help/location). */
    private fun sendLateFix() {
        lateFix?.cancel()
        lateFix = lifecycleScope.launch(Dispatchers.IO) {
            val fix = deps.location.currentFix(LATE_FIX_MS) ?: return@launch
            deps.outbox.enqueue(Outbox.KIND_HELP_LOCATION, CareApi.PATH_HELP_LOCATION, json.encodeToString(fix))
            deps.sync.drainOutbox()
        }
    }

    /** "Thank you." is the answer's acknowledgement, not a state: after THANK_YOU_MS the face goes back to
     *  what is true now (a carer's visit, "All well"). Left on, it hid the visit line until a restart. */
    private fun clearThankYouLater() {
        thankYou?.cancel()
        thankYou = lifecycleScope.launch {
            delay(THANK_YOU_MS)
            deps.status.value = deps.status.value.copy(lastAnswer = null)
        }
    }

    companion object {
        /** How long "Thank you." stays on the face after an answer. */
        const val THANK_YOU_MS = 30_000L
        /** How long a Help request waits for a location fix before it is written to the outbox. */
        const val HELP_FIX_MS = 2_000L
        /** How long the watch keeps looking for a position after a Help request sent without one. */
        const val LATE_FIX_MS = 60_000L
        const val NOTIFICATION_ID = 1
        const val ACTION_OK = "care.ira.watch.OK"
        const val ACTION_HELP = "care.ira.watch.HELP"
        const val ACTION_HELP_YES = "care.ira.watch.HELP_YES"
        const val ACTION_HELP_NO = "care.ira.watch.HELP_NO"
        /** How often the "Do you need help?" window is checked: its deadline is never more than this late. */
        const val CONFIRM_TICK_MS = 250L
        const val ACTION_NOT_OK = "care.ira.watch.NOT_OK"
        const val ACTION_SYNC = "care.ira.watch.SYNC"
        const val ACTION_TALK = "care.ira.watch.TALK"
        const val ACTION_REMINDER = "care.ira.watch.REMINDER"
        const val EXTRA_CHOICE = "choice"
        const val POLL_MS = 60_000L
        const val TICK_MS = 5_000L
        /** The outbox's longest back-off (Outbox.maxBackoffMs). */
        const val RETRY_WAIT_CAP_MS = 5 * 60_000L
        const val FALL_LISTEN_MS = 4_000L
        const val LISTEN_MS = 20_000L

        /** Starts the service if Android allows a health foreground service now
         *  ([ForegroundPermission]); returns whether it was started. Without the permission
         *  Android would throw and kill the app, so it waits for the permission screen. */
        fun start(context: Context): Boolean = startWith(context, Intent(context, CareForegroundService::class.java))

        fun send(context: Context, action: String): Boolean =
            startWith(context, Intent(context, CareForegroundService::class.java).setAction(action))

        /** A reminder's button on the home screen. */
        fun sendChoice(context: Context, choice: ReminderChoice): Boolean =
            startWith(context, Intent(context, CareForegroundService::class.java)
                .setAction(ACTION_REMINDER).putExtra(EXTRA_CHOICE, choice.wire))

        private fun startWith(context: Context, intent: Intent): Boolean {
            if (!ForegroundPermission.allowed(context)) return false
            context.startForegroundService(intent)
            return true
        }
    }
}
