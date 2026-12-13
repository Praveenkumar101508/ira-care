package care.ira.watch.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit

/** One reading as the backend's `/care/devices/me/report` takes it. `quality` is the sensor's own word on
 *  the sample (D-163): "ok", "poor" (Android's SENSOR_STATUS_ACCURACY_LOW) or "unknown" when the source does
 *  not say. The server never feeds a "poor" heart rate to the heart-rate rule. */
@Serializable
data class Reading(
    val kind: String,
    val value: Double,
    @SerialName("recorded_at") val recordedAt: String,
    val unit: String = "",
    val quality: String = QUALITY_UNKNOWN,
) {
    companion object {
        const val QUALITY_OK = "ok"
        const val QUALITY_POOR = "poor"
        const val QUALITY_UNKNOWN = "unknown"
    }
}

@Serializable
data class DeviceReport(
    val readings: List<Reading> = emptyList(),
    @SerialName("battery_percent") val batteryPercent: Int? = null,
    @SerialName("on_wrist") val onWrist: Boolean? = null,
    @SerialName("background_sensor_permission") val backgroundSensorPermission: Boolean? = null,
    @SerialName("app_version") val appVersion: String? = null,
    /** G2: urgent events (Help, a fall) still waiting in the outbox for the server's answer. */
    @SerialName("outbox_pending") val outboxPending: Int? = null,
    /** G5: whether Talk can hear the person. */
    @SerialName("microphone_permission") val microphonePermission: Boolean? = null,
    /** G4: Talk's last failure (TalkFailure.code), and when, as an ISO time. */
    @SerialName("talk_last_error") val talkLastError: String? = null,
    @SerialName("talk_last_error_at") val talkLastErrorAt: String? = null,
    /** R8 (D-154): on the charger, so a charging watch under the battery level is not alerted on. */
    val charging: Boolean? = null,
    /** R17 (D-154): which network carries the traffic ("cellular", "wifi", "none", "unknown") and the SIM ("ready", "absent", "unknown"). */
    val network: String? = null,
    @SerialName("sim_state") val simState: String? = null,
    /** R1 (D-168): the app's last crash (CrashRecorder): when, and the exception's class. Never the message or the stack. */
    @SerialName("last_crash_at") val lastCrashAt: String? = null,
    @SerialName("last_crash_kind") val lastCrashKind: String? = null,
    /** R1 (D-168): whether Android's battery saver leaves IRA running in the background. */
    @SerialName("battery_optimisation_ignored") val batteryOptimisationIgnored: Boolean? = null,
)

/** A hard knock while the watch was off the wrist (R12, D-155): a device event the server turns into a notice, never a fall. */
@Serializable
data class ImpactOffWrist(
    @SerialName("peak_g") val peakG: Double,
    @SerialName("recorded_at") val recordedAt: String,
)

@Serializable
data class ReportAck(val accepted: Int, val stored: Int)

@Serializable
data class PairRequest(
    @SerialName("pairing_code") val pairingCode: String,
    @SerialName("app_version") val appVersion: String = "",
)

/** Asking for a short code to show (server: care/watch_codes.py). */
@Serializable
data class WatchCodeRequest(
    val model: String = "",
    @SerialName("app_version") val appVersion: String = "",
)

/** The code the watch shows, like K7P-4QX, and the secret only the watch checks with. */
@Serializable
data class WatchCode(
    val code: String,
    @SerialName("check_secret") val checkSecret: String,
    @SerialName("expires_in") val expiresIn: Int,
    @SerialName("check_every_s") val checkEveryS: Int = 3,
)

@Serializable
data class WatchCodeCheck(@SerialName("check_secret") val checkSecret: String)

/** "waiting", or "ready" with the pairing code to pair with (handed over once). */
@Serializable
data class WatchCodeState(
    val status: String,
    @SerialName("pairing_code") val pairingCode: String? = null,
    @SerialName("expires_in") val expiresIn: Int? = null,
)

@Serializable
data class PairedDevice(
    val id: String,
    @SerialName("person_id") val personId: String,
    val status: String,
    @SerialName("device_token") val deviceToken: String,
)

@Serializable
data class DueCheckin(
    val id: String,
    val status: String,
    @SerialName("question_kind") val questionKind: String,
    @SerialName("question_text") val questionText: String,
    /** A safety question ("Are you OK?"): vibrate first, speak at once, shorter wait. */
    val safety: Boolean = false,
    /** Set when the question is a due reminder (care/personal.py): the watch shows its buttons. */
    @SerialName("reminder_id") val reminderId: String? = null,
)

@Serializable
data class CheckinAnswer(val text: String = "", val via: String = "voice", val choice: String? = null)

/** Where the watch was when the SOS started. Sent once with the request, never streamed. */
@Serializable
data class LocationFix(
    val latitude: Double,
    val longitude: Double,
    @SerialName("accuracy_m") val accuracyM: Double? = null,
    @SerialName("recorded_at") val recordedAt: String? = null,
)

@Serializable
data class HelpRequest(
    val via: String = "button",
    val note: String = "",
    val location: LocationFix? = null,
    /** The fall incident the request is for (D-092), when it comes from a fall countdown. */
    @SerialName("incident_id") val incidentId: String? = null,
)

/** The carer's fall settings, as `GET /devices/me` returns them. Thresholds, not medical claims. */
@Serializable
data class FallSettingsDto(
    @SerialName("fall_detection_enabled") val enabled: Boolean = true,
    @SerialName("fall_countdown_s") val countdownS: Int = 30,
    @SerialName("fall_impact_g") val impactG: Double = 2.5,
    @SerialName("fall_still_seconds") val stillSeconds: Int = 20,
    @SerialName("fall_still_threshold_g") val stillThresholdG: Double = 0.3,
    /** The confirmation stage before the question (FallConfirmation): off until the carer's settings say so. */
    @SerialName("fall_confirm_before_asking") val confirmBeforeAsking: Boolean = false,
)

/** The carer's heart-rate range and how often ordinary readings go up, as `GET /devices/me` returns them. */
@Serializable
data class ReadingSettingsDto(
    @SerialName("heart_rate_min") val heartRateMin: Int? = null,
    @SerialName("heart_rate_max") val heartRateMax: Int? = null,
    @SerialName("reading_upload_interval_s") val uploadIntervalS: Int = 60,
) {
    fun outOfRange(bpm: Double): Boolean =
        (heartRateMin != null && bpm < heartRateMin) || (heartRateMax != null && bpm > heartRateMax)
}

/** The true state of the person's SOS, from the server. */
@Serializable
data class SosStateDto(
    val state: String = "idle",
    @SerialName("alert_id") val alertId: String? = null,
    @SerialName("responder_name") val responderName: String? = null,
    val kind: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
    /** Carers' visits, from the server (109): none, expected, late, or here. */
    val visit: VisitStateDto? = null,
)

@Serializable
data class SosSeenBody(@SerialName("alert_id") val alertId: String, val state: String)

@Serializable
data class VisitStateDto(
    val state: String = "none",
    @SerialName("carer_name") val carerName: String? = null,
    @SerialName("visit_id") val visitId: String? = null,
    @SerialName("planned_start") val plannedStart: String? = null,
    val since: String? = null,
)

@Serializable
data class DeviceMe(
    val id: String,
    val status: String,
    val fall: FallSettingsDto = FallSettingsDto(),
    val readings: ReadingSettingsDto = ReadingSettingsDto(),
    val sos: SosStateDto = SosStateDto(),
    val profile: ProfileDto = ProfileDto(),
    val activity: ActivitySettingsDto = ActivitySettingsDto(),
    val help: HelpSettingsDto = HelpSettingsDto(),
    val fallback: FallbackSettingsDto = FallbackSettingsDto(),
)

/**
 * How long Help or the start of a fall may wait in the outbox, not yet delivered, before the fallback
 * channel is used (R16, D-170), as `GET /devices/me` returns it. 120 s when the server says nothing.
 */
@Serializable
data class FallbackSettingsDto(@SerialName("fallback_after_s") val afterS: Int = 120)

/**
 * The Help button's "Do you need help?" window (R10, D-169), as `GET /devices/me` returns it. 10 s when the
 * server says nothing; 0 sends at once. Silence always sends (HelpConfirm).
 */
@Serializable
data class HelpSettingsDto(@SerialName("help_confirm_s") val confirmS: Int = 10)

/** The person answered No ("I'm fine") to "Do you need help?" (R10): when, and the window they were given. */
@Serializable
data class HelpCancelled(
    @SerialName("cancelled_at") val cancelledAt: String,
    @SerialName("confirm_window_s") val confirmWindowS: Int,
)

/** Whether the person's `activity_sharing` consent is granted. Missing means no: nothing is sent. */
@Serializable
data class ActivitySettingsDto(val sharing: Boolean = false)

/** Hourly activity summaries, as `/care/devices/me/activity` takes them. */
@Serializable
data class ActivityReport(val periods: List<care.ira.watch.activity.ActivityPeriod>)

/** A wellness reading for `/devices/me/health` (D-142): blood oxygen from a Galaxy Watch. */
@Serializable
data class HealthReadingDto(val kind: String, val value: Double, val recorded_at: String)

@Serializable
data class HealthReportDto(val readings: List<HealthReadingDto>)

/** `not_shared` names the kinds the person does not share: the server stored none of those. */
@Serializable
data class HealthAck(val stored: Int = 0, val not_shared: List<String> = emptyList(), val shared: List<String> = emptyList())

/** `sharing` false: the consent is not granted, nothing was stored, and the watch stops sending. */
@Serializable
data class ActivityAck(val accepted: Int = 0, val stored: Int = 0, val sharing: Boolean = false)

/** How IRA speaks to this person (110): set by the person or their representative, applied here. */
@Serializable
data class ProfileDto(
    val pace: String = "normal",
    @SerialName("prompting_level") val promptingLevel: String = "standard",
    @SerialName("speech_rate") val speechRate: Float = 0.9f,
    @SerialName("repeat_after_s") val repeatAfterS: Int = 60,
    val repeats: Int = 1,
    val voice: Boolean = true,
    val touch: Boolean = true,
    val vibration: Boolean = true,
    /** R30 (D-161): ordinary lines at this volume (0.5 to 1.0); help and fall lines always at the maximum. */
    val volume: Float = 0.8f,
    /** R30 (D-161): every text size on the face is multiplied by this (1.0 to 1.6). */
    @SerialName("text_scale") val textScale: Float = 1.0f,
)

@Serializable
data class TalkRequest(val text: String)

/** What the server said back, sentence by sentence, and what to do at the end. */
data class TalkOutcome(val sentences: List<String>, val action: JsonObject?, val needsHelp: Boolean)

@Serializable
data class FallStart(
    @SerialName("peak_g") val peakG: Double,
    @SerialName("still_seconds") val stillSeconds: Int,
    /** The fall incident (D-092): one id per countdown, sent with every event for it. */
    @SerialName("incident_id") val incidentId: String? = null,
    /** 1 for the detection that started the countdown; 2, 3 ... for later ones attached to it. */
    val detection: Int? = null,
)

/** "I'm OK" during a fall countdown, for one incident (D-092). */
@Serializable
data class FallOk(@SerialName("incident_id") val incidentId: String? = null)

/** What went wrong talking to the backend, in a way the caller can act on. */
sealed class ApiOutcome<out T> {
    data class Ok<T>(val value: T) : ApiOutcome<T>()
    /** No network, a timeout, or a server that cannot answer now (5xx, 408, 425, 429): keep the data and try later. */
    data class Offline(val reason: String) : ApiOutcome<Nothing>()
    /** The token is no longer accepted: the watch must be paired again. */
    object Unauthorised : ApiOutcome<Nothing>()
    /** A definite answer other than success or 401 (a 4xx refusal). 5xx, 408, 425 and 429 are
     *  [Offline] instead: the request is kept and retried. */
    data class Failed(val status: Int, val body: String) : ApiOutcome<Nothing>()
}

/**
 * The watch's side of the care API. Every call is synchronous and meant to be
 * run off the main thread (the foreground service and the sync worker do).
 */
class CareApi(
    /** Asked at each call: a test build's watch may be given its server's address at pairing (TestServer). */
    private val baseUrlOf: () -> String,
    private val tokenProvider: () -> String?,
    private val client: OkHttpClient = defaultClient(),
    /** How long the SOS stream may stay silent before the watch treats the link as dead and reconnects. */
    private val streamReadTimeoutMs: Long = STREAM_READ_TIMEOUT_MS,
) {
    constructor(baseUrl: String, tokenProvider: () -> String?, client: OkHttpClient = defaultClient(),
                streamReadTimeoutMs: Long = STREAM_READ_TIMEOUT_MS) :
        this({ baseUrl }, tokenProvider, client, streamReadTimeoutMs)

    private val baseUrl: String get() = baseUrlOf()
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false }
    private val mediaType = "application/json; charset=utf-8".toMediaType()
    /**
     * The SOS stream is held open, so the ordinary read timeout does not apply; but a link that has
     * gone dead without a close (a watch leaving Wi-Fi, a tunnel dropping the connection) must not hold
     * the watch for ever either. The server writes a heartbeat line every 30 s (care/sos.py), so a
     * stream silent for STREAM_READ_TIMEOUT_MS is dead: the read fails, the caller reconnects, and the
     * reconnected stream hands the current state over at once. With no timeout at all (before
     * 9 December 2026) a watch whose connection died silently never saw "[Name] is on the way".
     */
    private val streamClient: OkHttpClient = client.newBuilder().readTimeout(streamReadTimeoutMs, TimeUnit.MILLISECONDS).build()

    fun pair(code: String, appVersion: String): ApiOutcome<PairedDevice> =
        post("/api/v1/care/devices/pair", json.encodeToString(PairRequest(code, appVersion)), auth = false)
            .map { json.decodeFromString<PairedDevice>(it) }

    /** A short code for the watch to show; someone in the family types it on the dashboard. */
    fun watchCode(model: String, appVersion: String): ApiOutcome<WatchCode> =
        post(PATH_WATCH_CODE, json.encodeToString(WatchCodeRequest(model.take(80), appVersion.take(40))), auth = false)
            .map { json.decodeFromString<WatchCode>(it) }

    /** Whether the code has been typed yet. Failed(404): the code expired, ask for a new one. */
    fun checkWatchCode(checkSecret: String): ApiOutcome<WatchCodeState> =
        post(PATH_WATCH_CODE_CHECK, json.encodeToString(WatchCodeCheck(checkSecret)), auth = false)
            .map { json.decodeFromString<WatchCodeState>(it) }

    fun report(report: DeviceReport): ApiOutcome<ReportAck> =
        post("/api/v1/care/devices/me/report", json.encodeToString(report))
            .map { json.decodeFromString<ReportAck>(it) }

    /** Closed hours of activity estimate; only ever called by `ActivitySharing`, under consent. */
    fun activity(periods: List<care.ira.watch.activity.ActivityPeriod>): ApiOutcome<ActivityAck> =
        post(PATH_ACTIVITY, json.encodeToString(ActivityReport(periods)))
            .map { json.decodeFromString<ActivityAck>(it) }

    /** Wellness readings (blood oxygen, D-142). Stored only if the person shares that kind; never an alert. */
    fun health(readings: List<HealthReadingDto>): ApiOutcome<HealthAck> =
        post(PATH_HEALTH, json.encodeToString(HealthReportDto(readings)))
            .map { json.decodeFromString<HealthAck>(it) }

    /** The watch's own record and the carer's fall settings; asked after each sync. */
    fun me(): ApiOutcome<DeviceMe> =
        get("/api/v1/care/devices/me").map { json.decodeFromString<DeviceMe>(it) }

    /** The fall countdown has started: the server opens an asking alert and keeps its own deadline. */
    fun fallStarted(start: FallStart): ApiOutcome<JsonObject> =
        post("/api/v1/care/devices/me/fall", json.encodeToString(start)).map { json.parseToJsonElement(it).jsonObject }

    /** The wearer confirmed unpairing: the server ends this token and tells the care circle. */
    fun unpair(): ApiOutcome<JsonObject> =
        post("/api/v1/care/devices/me/unpair", "{}").map { json.parseToJsonElement(it).jsonObject }

    /** The person tapped I'm OK during the countdown. */
    fun fallOk(): ApiOutcome<JsonObject> =
        post("/api/v1/care/devices/me/fall/ok", "{}").map { json.parseToJsonElement(it).jsonObject }

    /**
     * Talk to IRA. The server streams one JSON object per line; `onSentence` is
     * called for each sentence as it arrives so the watch can speak it at once.
     */
    fun talk(text: String, onSentence: (String) -> Unit): ApiOutcome<TalkOutcome> {
        val token = tokenProvider() ?: return ApiOutcome.Unauthorised
        val request = Request.Builder().url("$baseUrl/api/v1/care/devices/me/talk")
            .header(TOKEN_HEADER, token).post(json.encodeToString(TalkRequest(text)).toRequestBody(mediaType)).build()
        return try {
            client.newCall(request).execute().use { response ->
                if (response.code == 401) return ApiOutcome.Unauthorised
                if (!response.isSuccessful) return ApiOutcome.Failed(response.code, response.body?.string()?.take(300) ?: "")
                val sentences = mutableListOf<String>()
                var action: JsonObject? = null
                var needsHelp = false
                val source = response.body?.source() ?: return ApiOutcome.Failed(response.code, "empty")
                while (true) {
                    val line = source.readUtf8Line() ?: break
                    if (line.isBlank()) continue
                    val obj = json.parseToJsonElement(line).jsonObject
                    obj["sentence"]?.let { el ->
                        val s = (el as? JsonPrimitive)?.content ?: return@let
                        sentences += s; onSentence(s)
                    }
                    if ((obj["done"] as? JsonPrimitive)?.content == "true") {
                        action = obj["action"] as? JsonObject
                        needsHelp = (obj["needs_help"] as? JsonPrimitive)?.content == "true"
                    }
                }
                ApiOutcome.Ok(TalkOutcome(sentences, action, needsHelp))
            }
        } catch (e: IOException) {
            ApiOutcome.Offline(e.javaClass.simpleName)
        }
    }

    /**
     * One of IRA's lines in IRA's own voice (D-141): a WAV, or null when the server has no voice, is slow
     * past `timeoutMs`, or cannot be reached. Null is never an error: the watch then says it itself.
     */
    fun speechAudio(text: String, speed: Float, timeoutMs: Long): ByteArray? {
        val token = tokenProvider() ?: return null
        val body = JsonObject(mapOf("text" to JsonPrimitive(text.take(SPEECH_MAX_CHARS)), "speed" to JsonPrimitive(speed)))
        val request = Request.Builder().url("$baseUrl$PATH_SPEECH").header(TOKEN_HEADER, token)
            .post(body.toString().toRequestBody(mediaType)).build()
        val quick = client.newBuilder().callTimeout(timeoutMs, TimeUnit.MILLISECONDS).build()
        return try {
            quick.newCall(request).execute().use { r ->
                if (r.isSuccessful && r.header("Content-Type")?.startsWith("audio/wav") == true) r.body?.bytes() else null
            }
        } catch (e: IOException) {
            null
        }
    }

    fun help(request: HelpRequest, idempotencyKey: String? = null): ApiOutcome<JsonObject> =
        post("/api/v1/care/devices/me/help", json.encodeToString(request), idempotencyKey = idempotencyKey)
            .map { json.parseToJsonElement(it).jsonObject }

    /**
     * An urgent event from the outbox: the path and body exactly as queued, with
     * the event's idempotency key, so a re-send is recognised by the server.
     */
    fun sendUrgent(path: String, body: String, idempotencyKey: String): ApiOutcome<String> =
        post(path, body, idempotencyKey = idempotencyKey)

    /** The state the wrist must show for the current SOS, asked once. */
    fun sosState(): ApiOutcome<SosStateDto> =
        get("/api/v1/care/devices/me/sos").map { json.decodeFromString<SosStateDto>(it) }

    /**
     * The same state, pushed by the server: one JSON line now and one on every
     * change, the connection held open. `onState` is called for each. Returns
     * when the server closes the stream (the caller reconnects) or the link drops.
     */
    fun sosStream(onState: (SosStateDto) -> Unit): ApiOutcome<Unit> {
        val token = tokenProvider() ?: return ApiOutcome.Unauthorised
        val request = Request.Builder().url("$baseUrl/api/v1/care/devices/me/sos/stream").header(TOKEN_HEADER, token).get().build()
        return try {
            streamClient.newCall(request).execute().use { response ->
                if (response.code == 401) return ApiOutcome.Unauthorised
                if (!response.isSuccessful) return ApiOutcome.Failed(response.code, response.body?.string()?.take(300) ?: "")
                val source = response.body?.source() ?: return ApiOutcome.Failed(response.code, "empty")
                while (true) {
                    val line = source.readUtf8Line() ?: break
                    if (line.isBlank()) continue
                    val obj = json.parseToJsonElement(line).jsonObject
                    if (obj.containsKey("state")) onState(json.decodeFromJsonElement(SosStateDto.serializer(), obj))
                }
                ApiOutcome.Ok(Unit)
            }
        } catch (e: IOException) {
            ApiOutcome.Offline(e.javaClass.simpleName)
        }
    }

    /** The due check-in, or null when there is none (or it is quiet hours). */
    fun dueCheckin(): ApiOutcome<DueCheckin?> =
        get("/api/v1/care/devices/me/checkins/due").map { body ->
            val element: JsonElement = json.parseToJsonElement(body).jsonObject["checkin"] ?: JsonNull
            if (element is JsonNull) null else json.decodeFromJsonElement(DueCheckin.serializer(), element)
        }

    fun repeated(checkinId: String): ApiOutcome<Unit> =
        post("/api/v1/care/devices/me/checkins/$checkinId/repeated", "{}").map { }

    fun answer(checkinId: String, answer: CheckinAnswer): ApiOutcome<Unit> =
        post("/api/v1/care/devices/me/checkins/$checkinId/answer", json.encodeToString(answer)).map { }

    /** The wrist showed "[Name] is here" (109): the person saw it. */
    fun acknowledgeVisit(visitId: String): ApiOutcome<Unit> =
        post("/api/v1/care/devices/me/visits/$visitId/acknowledge", "{}").map { }

    /** The SOS screen drew this state (G1): kept by the server for the dashboard's "Seen on the watch". */
    fun sosSeen(alertId: String, state: String): ApiOutcome<Unit> =
        post("/api/v1/care/devices/me/sos/seen", json.encodeToString(SosSeenBody(alertId, state))).map { }

    fun missed(checkinId: String): ApiOutcome<Unit> =
        post("/api/v1/care/devices/me/checkins/$checkinId/missed", "{}").map { }

    private fun get(path: String): ApiOutcome<String> = execute(Request.Builder().url(baseUrl + path).get(), auth = true)

    private fun post(path: String, body: String, auth: Boolean = true, idempotencyKey: String? = null): ApiOutcome<String> {
        val builder = Request.Builder().url(baseUrl + path).post(body.toRequestBody(mediaType))
        if (idempotencyKey != null) builder.header(IDEMPOTENCY_HEADER, idempotencyKey)
        return execute(builder, auth)
    }

    private fun execute(builder: Request.Builder, auth: Boolean): ApiOutcome<String> {
        if (auth) {
            val token = tokenProvider() ?: return ApiOutcome.Unauthorised
            builder.header(TOKEN_HEADER, token)
        }
        return try {
            client.newCall(builder.build()).execute().use { response ->
                val text = response.body?.string() ?: ""
                when {
                    response.isSuccessful -> ApiOutcome.Ok(text)
                    response.code == 401 -> ApiOutcome.Unauthorised
                    // The server could not deal with it NOW (it is down, restarting, behind a
                    // proxy that cannot reach it, or asking us to slow down): keep it and try
                    // again. Treating these as a definite answer threw an unsent Help request
                    // away during any server outage.
                    isRetryable(response.code) -> ApiOutcome.Offline("server answered ${response.code}")
                    else -> ApiOutcome.Failed(response.code, text.take(300))
                }
            }
        } catch (e: IOException) {
            ApiOutcome.Offline(e.javaClass.simpleName)
        }
    }

    companion object {
        /** Three missed heartbeats (the server sends one every 30 s). */
        const val STREAM_READ_TIMEOUT_MS = 90_000L
        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .build()

        /** Answers that mean "not now", never "no": 5xx, 408 (timeout), 425 (too early), 429 (slow down). */
        fun isRetryable(code: Int): Boolean = code >= 500 || code == 408 || code == 425 || code == 429

        const val TOKEN_HEADER = "X-Device-Token"
        const val IDEMPOTENCY_HEADER = "X-Idempotency-Key"
        const val PATH_HELP = "/api/v1/care/devices/me/help"
        const val PATH_SPEECH = "/api/v1/care/devices/me/speech"
        /** The server speaks at most this much at once (care/voice.py MAX_CHARS). */
        const val SPEECH_MAX_CHARS = 400
        const val PATH_WATCH_CODE = "/api/v1/care/devices/pair/start"
        const val PATH_WATCH_CODE_CHECK = "/api/v1/care/devices/pair/check"
        const val PATH_HELP_LOCATION = "/api/v1/care/devices/me/help/location"
        const val PATH_HELP_CANCELLED = "/api/v1/care/devices/me/help/cancelled"
        const val PATH_FALL = "/api/v1/care/devices/me/fall"
        const val PATH_IMPACT_OFF_WRIST = "/api/v1/care/devices/me/impact-off-wrist"
        const val PATH_FALL_OK = "/api/v1/care/devices/me/fall/ok"
        const val PATH_ACTIVITY = "/api/v1/care/devices/me/activity"
        const val PATH_HEALTH = "/api/v1/care/devices/me/health"
        fun pathAnswer(checkinId: String) = "/api/v1/care/devices/me/checkins/$checkinId/answer"
        fun pathMissed(checkinId: String) = "/api/v1/care/devices/me/checkins/$checkinId/missed"
    }
}

inline fun <T, R> ApiOutcome<T>.map(transform: (T) -> R): ApiOutcome<R> = when (this) {
    is ApiOutcome.Ok -> ApiOutcome.Ok(transform(value))
    is ApiOutcome.Offline -> this
    is ApiOutcome.Unauthorised -> this
    is ApiOutcome.Failed -> this
}
