package care.ira.watch.debug

import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.net.Uri
import care.ira.watch.core.WearEvents
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer

/**
 * Debug builds only: the record behind [WearEvents] for the ordinary-wear protocol
 * (docs/device/ORDINARY_WEAR_PROTOCOL.md). Each event is a kind and a time, nothing else, kept in the app's own
 * preferences; [summary] turns the record into counts, counts per wearing hour and per day, and the gaps in
 * the battery samples that mark a watch that was off or an app that was not running. [Init] installs the sink
 * when the process starts, so the service's first event is counted.
 */
object WearLog {
    private const val PREFS = "ira_wear_log"
    private const val KEY_EVENTS = "events"
    private const val MAX_EVENTS = 5_000
    private val serializer = ListSerializer(WearEvent.serializer())

    fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun events(context: Context): List<WearEvent> =
        runCatching { DeviceDiagnostics.json.decodeFromString(serializer, prefs(context).getString(KEY_EVENTS, "[]") ?: "[]") }
            .getOrDefault(emptyList())

    @Synchronized
    fun append(context: Context, kind: String, atMs: Long) {
        val next = (events(context) + WearEvent(atMs, kind)).takeLast(MAX_EVENTS)
        prefs(context).edit().putString(KEY_EVENTS, DeviceDiagnostics.json.encodeToString(serializer, next)).apply()
    }

    fun clear(context: Context) = prefs(context).edit().putString(KEY_EVENTS, "[]").apply()

    /** The protocol's counts since [sinceMs], up to [nowMs]. Wearing hours exclude gaps longer than [gapMs] between
     *  battery samples (the sampler runs every 15 minutes while the app is alive). */
    fun summary(events: List<WearEvent>, samples: List<BatterySample>, sinceMs: Long, nowMs: Long, gapMs: Long = 45 * 60_000L): WearSummary {
        val ev = events.filter { it.atMs >= sinceMs && it.atMs <= nowMs }
        val counts = ev.groupingBy { it.kind }.eachCount().toSortedMap()
        val n = { k: String -> counts[k] ?: 0 }
        val t = samples.map { it.atMs }.filter { it in sinceMs..nowMs }.sorted()
        var gaps = 0
        var gapMsTotal = 0L
        for (i in 1 until t.size) {
            val g = t[i] - t[i - 1]
            if (g > gapMs) { gaps++; gapMsTotal += g }
        }
        val elapsedMs = (nowMs - sinceMs).coerceAtLeast(0L)
        val wearingHours = (elapsedMs - gapMsTotal).coerceAtLeast(0L) / 3_600_000.0
        val days = elapsedMs / 86_400_000.0
        val perHour = { k: Int -> if (wearingHours >= 0.25) k / wearingHours else null }
        val perDay = { k: Int -> if (days >= 0.25) k / days else null }
        return WearSummary(
            sinceMs = sinceMs, untilMs = nowMs, elapsedHours = elapsedMs / 3_600_000.0, wearingHours = wearingHours,
            dataGaps = gaps, dataGapHours = gapMsTotal / 3_600_000.0,
            counts = counts,
            suspectedFalls = n(WearEvents.SUSPECTED_FALL), countdownsCancelled = n(WearEvents.COUNTDOWN_CANCELLED),
            fallsEscalated = n(WearEvents.FALL_ESCALATED), helpPressed = n(WearEvents.HELP_PRESSED),
            urgentDelivered = n(WearEvents.URGENT_DELIVERED), urgentWaiting = n(WearEvents.URGENT_WAITING),
            serviceStarts = n(WearEvents.SERVICE_STARTED),
            suspectedFallsPerWearingHour = perHour(n(WearEvents.SUSPECTED_FALL)),
            suspectedFallsPerDay = perDay(n(WearEvents.SUSPECTED_FALL)),
            fallsEscalatedPerDay = perDay(n(WearEvents.FALL_ESCALATED)),
        )
    }

    /** Installs the sink when the debug process starts (declared in the debug manifest). */
    class Init : ContentProvider() {
        override fun onCreate(): Boolean {
            val app = context?.applicationContext ?: return false
            WearEvents.install(object : WearEvents.Sink {
                override fun record(kind: String, atMs: Long) = append(app, kind, atMs)
            })
            return true
        }
        override fun query(uri: Uri, projection: Array<String>?, selection: String?, selectionArgs: Array<String>?, sortOrder: String?): Cursor? = null
        override fun getType(uri: Uri): String? = null
        override fun insert(uri: Uri, values: ContentValues?): Uri? = null
        override fun delete(uri: Uri, selection: String?, selectionArgs: Array<String>?): Int = 0
        override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<String>?): Int = 0
    }
}

@Serializable
data class WearEvent(val atMs: Long, val kind: String)

@Serializable
data class WearSummary(
    val sinceMs: Long,
    val untilMs: Long,
    val elapsedHours: Double,
    val wearingHours: Double,
    val dataGaps: Int,
    val dataGapHours: Double,
    val counts: Map<String, Int>,
    val suspectedFalls: Int,
    val countdownsCancelled: Int,
    val fallsEscalated: Int,
    val helpPressed: Int,
    val urgentDelivered: Int,
    val urgentWaiting: Int,
    val serviceStarts: Int,
    val suspectedFallsPerWearingHour: Double?,
    val suspectedFallsPerDay: Double?,
    val fallsEscalatedPerDay: Double?,
)
