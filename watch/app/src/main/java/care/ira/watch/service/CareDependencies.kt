package care.ira.watch.service

import android.content.Context
import android.os.BatteryManager
import care.ira.watch.BuildConfig
import care.ira.watch.api.ApiOutcome
import care.ira.watch.api.CareApi
import care.ira.watch.core.Clock
import care.ira.watch.pairing.PairingStore
import care.ira.watch.queue.OfflineQueue
import care.ira.watch.storage.KeystoreKey
import care.ira.watch.storage.WearerFiles
import care.ira.watch.api.FallSettingsDto
import care.ira.watch.api.ProfileDto
import care.ira.watch.api.ReadingSettingsDto
import care.ira.watch.api.SosStateDto
import care.ira.watch.outbox.Outbox
import care.ira.watch.outbox.SosState
import care.ira.watch.outbox.SosWords
import care.ira.watch.outbox.VisitState
import care.ira.watch.outbox.UrgentEvent
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import care.ira.watch.sensors.AccelerometerSource
import care.ira.watch.sensors.AndroidAccelerometerSource
import care.ira.watch.sensors.AndroidLocationSource
import care.ira.watch.sensors.SimulatedSensorSource
import care.ira.watch.sensors.LocationSource
import care.ira.watch.sensors.SensorSource
import care.ira.watch.platform.AndroidConnectivity
import care.ira.watch.platform.AndroidHaptics
import care.ira.watch.platform.Connectivity
import care.ira.watch.platform.Haptics
import care.ira.watch.platform.PlatformDrivers
import care.ira.watch.platform.ServerChannel
import care.ira.watch.platform.SosStreamChannel
import care.ira.watch.platform.SpeechCapabilities
import care.ira.watch.voice.AndroidListener
import care.ira.watch.voice.AndroidSpeaker
import care.ira.watch.voice.Listener
import care.ira.watch.voice.Speaker
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import care.ira.watch.ui.TextScale

data class DeviceState(
    val battery: Int?, val onWrist: Boolean?, val permission: Boolean?, val appVersion: String,
    /** G2, G4, G5: urgent events waiting, the microphone permission, Talk's last failure and when (ISO). */
    val outboxPending: Int? = null, val microphone: Boolean? = null,
    val talkLastError: String? = null, val talkLastErrorAt: String? = null,
    /** R8, R17 (D-154): on the charger; the network carrying the traffic; the SIM. */
    val charging: Boolean? = null, val network: String? = null, val simState: String? = null,
    /** R1 (D-168): the last crash CrashRecorder kept (when, the exception's class) and the battery saver's answer. */
    val lastCrashAt: String? = null, val lastCrashKind: String? = null,
    val batteryOptimisationIgnored: Boolean? = null,
) {
    /** The report the server takes (`/devices/me/report`): these readings and every field of this state. */
    fun report(readings: List<care.ira.watch.api.Reading>): care.ira.watch.api.DeviceReport = care.ira.watch.api.DeviceReport(
        readings, battery, onWrist, permission, appVersion, outboxPending, microphone, talkLastError, talkLastErrorAt,
        charging = charging, network = network, simState = simState,
        lastCrashAt = lastCrashAt, lastCrashKind = lastCrashKind, batteryOptimisationIgnored = batteryOptimisationIgnored)
}

/** What the watch is showing right now, for the screen. */
data class WatchStatus(
    val paired: Boolean,
    val permissionGranted: Boolean,
    val question: String? = null,
    val listening: Boolean = false,
    val lastAnswer: String? = null,
    /** The true state of a Help request or a fall, as the server reports it (never guessed). */
    val sos: SosState = SosState.Idle,
    /** When the open Help request or fall started, for "Help sent at 16:05" on the wrist; null while idle. */
    val sosSinceMillis: Long? = null,
    /** The server's id for the SOS shown, for "seen on the watch" (G1); null while nothing is open. */
    val sosAlertId: String? = null,
    /** A carer's visit, as the server reports it (109). */
    val visit: VisitState = VisitState.None,
    val queued: Int = 0,
    /** Urgent events still waiting for the server's answer. */
    val urgentPending: Int = 0,
    val online: Boolean = true,
    /** Seconds left in a fall countdown, or null when none is running. */
    val fallCountdown: Int? = null,
    /** Seconds left to answer "Do you need help?" after the Help button (R10), or null when it is not asked. */
    val helpConfirm: Int? = null,
    /** A "Talk to IRA" exchange is in progress. */
    val talking: Boolean = false,
    /** The open question is a reminder of this kind: the screen shows its buttons (ReminderButtons). */
    val reminderKind: String? = null,
    /** The wearer's own activity line (ActivityWearerText), or null when there is nothing to say. */
    val activityLine: String? = null,
    /** What IRA is saying now, as a caption (CaptioningSpeaker), or null. */
    val caption: String? = null,
)

/**
 * The SOS state together with when it opened: set when a request opens, kept while it runs, cleared
 * when nothing is open. Every change of [WatchStatus.sos] goes through here.
 */
fun WatchStatus.withSos(next: SosState, nowMillis: Long): WatchStatus =
    copy(sos = next, sosSinceMillis = if (next is SosState.Idle) null else (sosSinceMillis ?: nowMillis))

/**
 * The app's wiring, built once. Real Android implementations here; tests
 * build the pieces they need directly with fakes.
 */
class CareDependencies private constructor(context: Context) {
    val clock: Clock = Clock.SYSTEM
    /** Sealing for everything the watch keeps (Keystore key); see care/ira/watch/storage. */
    // StorageFaults: the Keystore's sealer unchanged in release builds; the debug build adds the
    // emulator journey's storage-fault switch (src/debug, C-19.c).
    private val sealer = care.ira.watch.storage.StorageFaults.wrap(KeystoreKey.sealer())
    val pairing = PairingStore(context, sealer)
    /** Each wearer's readings and urgent events in that wearer's own files: never sent in another's name. */
    private val readingFiles = WearerFiles(context.filesDir, "readings") { pairing.personId }
    private val outboxFiles = WearerFiles(context.filesDir, "outbox") { pairing.personId }
    val queue = OfflineQueue({ readingFiles.current() }, sealer = sealer)
    /** Help, falls and answers, on disk until the server has answered. */
    val outbox = Outbox({ outboxFiles.current() }, clock, sealer = sealer)
    /**
     * Release builds: always BuildConfig.CARE_API_BASE_URL (https, set at build time). Debug builds
     * only: the test server's address typed at pairing, when there is one (src/debug TestServer).
     */
    val api = CareApi({ care.ira.watch.testserver.TestServer.baseUrl(context) }, { pairing.token })
    /** The platform's readings, or the scripted driver when the build asks for it (phase 8). */
    val sensors: SensorSource = if (BuildConfig.SIMULATED_SENSORS) SimulatedSensorSource(clock) else PlatformDrivers.sensors(context, clock)
    val platform: String = PlatformDrivers.NAME
    val haptics: Haptics = AndroidHaptics(context)
    val connectivity: Connectivity = AndroidConnectivity(context)
    /** Our own push channel: the server's held connection, nothing in between. */
    val channel: ServerChannel by lazy { SosStreamChannel(api) }
    val speech: SpeechCapabilities by lazy { SpeechCapabilities.probe(context) }
    /** Blood oxygen: a Galaxy Watch build made with the Samsung Health Sensor SDK only (D-142). */
    val spo2: care.ira.watch.health.Spo2Meter by lazy {
        if (care.ira.watch.BuildConfig.SPO2) care.ira.watch.health.Spo2Meters.create(context) else care.ira.watch.health.BloodOxygen.Unavailable
    }
    /** Asked once per SOS; never polled. */
    val location: LocationSource = AndroidLocationSource(context)
    val accelerometer: AccelerometerSource = AndroidAccelerometerSource(context)
    val gyroscope: care.ira.watch.sensors.GyroscopeSource = care.ira.watch.sensors.AndroidGyroscopeSource(context)
    /**
     * IRA Care Activity (WISDM, CC BY 4.0): what the wrist is doing. Each 10 s window stays on the
     * watch; only hourly summaries leave it, through [activitySharing], and only under the person's
     * activity-sharing consent. Null when the model asset is missing or malformed: then there is no
     * estimate at all.
     */
    private val activityModelText: String? = runCatching {
        context.assets.open(care.ira.watch.activity.ActivityModel.ASSET).bufferedReader().use { it.readText() }
    }.getOrNull()
    val activity: care.ira.watch.activity.ActivityMonitor? = activityModelText?.let { text ->
        runCatching { care.ira.watch.activity.ActivityMonitor(care.ira.watch.activity.ActivityModel.parse(text)) }.getOrNull()
    }
    private val activityFiles = WearerFiles(context.filesDir, "activity") { pairing.personId }
    val activitySharing: care.ira.watch.activity.ActivitySharing? = activity?.let {
        care.ira.watch.activity.ActivitySharing(
            care.ira.watch.activity.ActivitySummariser(
                care.ira.watch.activity.ActivityModelId.of(activityModelText!!),
                if (BuildConfig.SIMULATED_SENSORS) care.ira.watch.activity.ActivitySummariser.SOURCE_SIMULATED
                else care.ira.watch.activity.ActivitySummariser.SOURCE_DEVICE),
            care.ira.watch.activity.ActivityQueue({ activityFiles.current() }, sealer = sealer),
            send = { periods -> api.activity(periods) },
            pairedAtMillis = { pairing.pairedAtMillis },
        )
    }
    /** The trained fall model and its normalisation, when the build carries them; null means rules only. */
    val fallModel: Pair<care.ira.watch.sensors.Inference, care.ira.watch.sensors.FallModelSpec>? =
        care.ira.watch.sensors.TfLiteInference.load(context)
    /** The carer's fall settings, refreshed from the server after each sync. */
    @Volatile var fallSettings: FallSettingsDto = FallSettingsDto()
    /** What the confirmation stage last decided about a suspected fall (FallConfirmation), for the record. */
    @Volatile var lastFallConfirmation: care.ira.watch.sensors.FallConfirmation.Decision? = null
    /** The carer's heart-rate range and the upload interval, refreshed the same way. */
    @Volatile var readingSettings: ReadingSettingsDto = ReadingSettingsDto()
    /** How IRA speaks to this person (pace, prompting, channels), from the server. */
    @Volatile var profile: ProfileDto = ProfileDto()
    /** The person's "Do you need help?" window (R10, D-169), from the server; 10 s until it says otherwise. */
    @Volatile var helpSettings: care.ira.watch.api.HelpSettingsDto = care.ira.watch.api.HelpSettingsDto()
    /** How long Help or a fall start may wait undelivered before the fallback channel (R16, D-170); 120 s until the server says. */
    @Volatile var fallbackSettings: care.ira.watch.api.FallbackSettingsDto = care.ira.watch.api.FallbackSettingsDto()
    /** The second way out (R16): log-only in every build; the outbox keeps retrying regardless. */
    val fallback: care.ira.watch.platform.FallbackPolicy by lazy {
        care.ira.watch.platform.FallbackPolicy(care.ira.watch.platform.FallbackChannels.default(), clock) {
            fallbackSettings.afterS.coerceIn(30, 900) * 1000L
        }
    }
    /** The person's text size on the face (R30, D-161), applied by MainActivity as it changes. */
    val textScale = MutableStateFlow(TextScale.DEFAULT)
    private val json = Json { ignoreUnknownKeys = true }
    /** Every sentence spoken is also captioned on the face (CaptioningSpeaker; `status` is read when it speaks). */
    val speaker: Speaker = care.ira.watch.voice.CaptioningSpeaker(
        // IRA's own voice from the server (D-141); the watch's own voice for help, falls and when it is slow.
        AndroidSpeaker(context, care.ira.watch.voice.VoiceSource { text, speed, timeoutMs -> api.speechAudio(text, speed, timeoutMs) }),
        { c -> status.value = status.value.copy(caption = c) },
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.SupervisorJob() + kotlinx.coroutines.Dispatchers.Default),
    )
    val listener: Listener = AndroidListener(context)
    val sync = Syncer(this)
    val status = MutableStateFlow(WatchStatus(pairing.isPaired, sensors.backgroundPermissionGranted()))
    private val appContext = context.applicationContext

    @Volatile var lastOnWrist: Boolean? = null

    /** Talk's last failure (TalkFailure.code) and when, kept until the next sync reports it (G4). */
    @Volatile private var talkFailure: Pair<String, Long>? = null

    /** Talk could not hear the person: remember why, for the dashboard. */
    fun recordTalkFailure(why: care.ira.watch.voice.NotHeard) {
        care.ira.watch.voice.TalkFailure.code(why)?.let { talkFailure = it to clock.nowMillis() }
    }

    private fun microphoneAllowed(): Boolean = appContext.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) ==
        android.content.pm.PackageManager.PERMISSION_GRANTED

    fun deviceState(): DeviceState {
        val failure = talkFailure
        val crash = crashRecorder.last()
        return DeviceState(batteryPercent(), lastOnWrist, sensors.backgroundPermissionGranted(), BuildConfig.VERSION_NAME,
            outboxPending = outbox.size(), microphone = microphoneAllowed(),
            talkLastError = failure?.first, talkLastErrorAt = failure?.second?.let { java.time.Instant.ofEpochMilli(it).toString() },
            charging = charging(), network = linkInfo.network(), simState = linkInfo.simState(),
            lastCrashAt = crash?.at, lastCrashKind = crash?.kind, batteryOptimisationIgnored = batteryOptimisationIgnored())
    }

    /** R17: the network and the SIM, as closed words ("unknown" when Android will not say). */
    private val linkInfo = care.ira.watch.platform.AndroidLinkInfo(appContext)

    /** R1: the record CareApplication's crash handler keeps (when, the exception's class). */
    private val crashRecorder = care.ira.watch.core.CrashRecorder(
        java.io.File(appContext.filesDir, care.ira.watch.core.CrashRecorder.FILE_NAME))

    /** R8: on the charger, from the system's last battery broadcast; null when there is none. */
    private fun charging(): Boolean? = runCatching {
        appContext.registerReceiver(null, android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED))
            ?.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1)?.takeIf { it >= 0 }
    }.getOrNull().let { BatteryLevel.charging(it) }

    /** R1: whether Android's battery saver leaves IRA running; null when the platform will not say. */
    private fun batteryOptimisationIgnored(): Boolean? = runCatching {
        appContext.getSystemService(android.os.PowerManager::class.java)?.isIgnoringBatteryOptimizations(appContext.packageName)
    }.getOrNull()

    /** The battery level: the battery property where the device supports it, else the system's last
     *  battery broadcast (level / scale). Some devices, the emulator among them, answer the property with
     *  "unsupported", and the server then never learnt the battery level (CI run 46143245120). */
    private fun batteryPercent(): Int? {
        val bm = appContext.getSystemService(BatteryManager::class.java)
        val fromProperty = runCatching { bm?.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY) }.getOrNull()
        val sticky = runCatching {
            appContext.registerReceiver(null, android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED))
        }.getOrNull()
        return BatteryLevel.percent(fromProperty,
            sticky?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), sticky?.getIntExtra(BatteryManager.EXTRA_SCALE, -1))
    }

    /** The wearer confirmed unpairing (see pairing/Unpairing): the server first, then the watch. */
    fun unpairWatch(): care.ira.watch.pairing.Unpairing.Result =
        care.ira.watch.pairing.Unpairer({ api.unpair() }) { onUnauthorised() }.unpair()

    fun onUnauthorised() {
        pairing.clear()
        status.value = status.value.copy(paired = false)
    }

    /** The server's word on the SOS: the only source of "received", "on the way", "arrived". */
    fun applyServerSos(dto: SosStateDto) {
        val fromServer = SosState.fromServer(dto.state, dto.responderName)
        val current = status.value.sos
        val next = when {
            fromServer != null -> fromServer
            // Nothing open on the server: a request still in the outbox keeps its own state.
            current is SosState.Sending || current is SosState.WaitingForConnection -> current
            else -> SosState.Idle
        }
        val visit = dto.visit?.let { VisitState.fromServer(it.state, it.carerName, it.plannedStart) } ?: status.value.visit
        val arrivedNow = visit is VisitState.Here && status.value.visit !is VisitState.Here
        val alertId = if (fromServer != null) dto.alertId ?: status.value.sosAlertId else status.value.sosAlertId.takeIf { next != SosState.Idle }
        if (next != current || visit != status.value.visit || alertId != status.value.sosAlertId) {
            status.value = status.value.withSos(next, clock.nowMillis()).copy(visit = visit, sosAlertId = alertId)
        }
        // The news changed (on the way, arrived, closed): two soft taps, so it is not missed with the wrist down.
        if (SosWords.vibrates(current, next) && profile.vibration) haptics.pattern(Haptics.GENTLE)
        if (arrivedNow) onCarerArrived(dto.visit?.visitId)
    }

    private val seenReports = care.ira.watch.outbox.SosSeenReports()
    private val background = kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.SupervisorJob() + kotlinx.coroutines.Dispatchers.IO)

    /**
     * The face has drawn this SOS state (G1): tell the server once, off the main thread, so the dashboard
     * can say "Seen on the watch 16:07". Never changes what the wrist shows; a failure is tried again later.
     */
    fun sosShown(state: SosState) {
        val alertId = status.value.sosAlertId ?: return
        if (!seenReports.claim(alertId, state)) return
        val name = state.serverName() ?: return
        background.launch {
            if (api.sosSeen(alertId, name) !is ApiOutcome.Ok) seenReports.release(alertId, state)
        }
    }

    /** A carer has just arrived: the service vibrates the wrist, then the server is told the person saw it. */
    var onCarerArrived: (visitId: String?) -> Unit = { id -> if (id != null) api.acknowledgeVisit(id) }

    /** An urgent event reached the server. A Help or fall answer carries the SOS state. */
    fun onUrgentDelivered(event: UrgentEvent, responseBody: String) {
        status.value = status.value.copy(urgentPending = outbox.size())
        if (event.kind == Outbox.KIND_HELP) {
            val state = runCatching { json.parseToJsonElement(responseBody).jsonObject["sos"]?.jsonObject }.getOrNull()
            val name = (state?.get("responder_name") as? JsonPrimitive)?.content
            val alertId = (state?.get("alert_id") as? JsonPrimitive)?.takeIf { it.isString }?.content
            applyServerSos(SosStateDto(state = (state?.get("state") as? JsonPrimitive)?.content ?: "received", alertId = alertId,
                                       responderName = name))
        }
    }

    /** The server refused the event (a definite answer): it is not retried. */
    fun onUrgentRefused(event: UrgentEvent, httpStatus: Int) {
        status.value = status.value.copy(urgentPending = outbox.size())
        if (event.kind == Outbox.KIND_HELP && status.value.sos is SosState.Sending) {
            // A refused Help request must never read as help coming: ask the server what it holds.
            when (val s = api.sosState()) {
                is ApiOutcome.Ok -> applyServerSos(s.value)
                else -> status.value = status.value.withSos(SosState.WaitingForConnection, clock.nowMillis())
            }
        }
    }

    /** Set by the service: drain the outbox again at this wall-clock time (when the back-off ends). */
    var onRetryAt: (atMillis: Long) -> Unit = {}

    /** The server could not be reached; the outbox will retry, when its back-off ends. */
    fun onUrgentWaiting(event: UrgentEvent) {
        status.value = status.value.copy(urgentPending = outbox.size())
        outbox.nextAttemptAt()?.let { onRetryAt(it) }
        if (event.kind == Outbox.KIND_HELP || event.kind == Outbox.KIND_FALL_STARTED) {
            status.value = status.value.withSos(SosState.WaitingForConnection, clock.nowMillis())
        }
    }

    fun statusFlow(): StateFlow<WatchStatus> = status

    companion object {
        @Volatile private var instance: CareDependencies? = null

        fun get(context: Context): CareDependencies =
            instance ?: synchronized(this) { instance ?: CareDependencies(context.applicationContext).also { instance = it } }
    }
}
