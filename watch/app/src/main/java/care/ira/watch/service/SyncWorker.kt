package care.ira.watch.service

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import care.ira.watch.api.ApiOutcome
import care.ira.watch.api.DeviceReport
import care.ira.watch.outbox.SosState
import care.ira.watch.outbox.UrgentEvent
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import care.ira.watch.ui.TextScale

/**
 * Sends what the offline queue holds, every 15 minutes (the shortest period
 * WorkManager allows) and whenever the service asks. The foreground service
 * also syncs on its own after every check-in; this worker is the safety net
 * that runs even if the service was killed.
 */
class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        val deps = CareDependencies.get(applicationContext)
        if (!deps.pairing.isPaired) return@withContext Result.success()
        when (deps.sync.syncOnce()) {
            SyncResult.Done, SyncResult.NothingToSend -> Result.success()
            SyncResult.Offline -> Result.retry()
            SyncResult.Unauthorised -> Result.success()   // the service shows the pairing screen
        }
    }

    companion object {
        const val NAME = "care_sync"

        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<SyncWorker>(15, TimeUnit.MINUTES).build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(NAME, ExistingPeriodicWorkPolicy.KEEP, request)
        }
    }
}

enum class SyncResult { Done, NothingToSend, Offline, Unauthorised }

/** Logcat tag for the outbox's attempts (the emulator journey reads it, C-20.b). */
internal const val OUTBOX_TAG = "IraOutbox"

/**
 * Drains the outbox first (Help, falls, answers: each with its idempotency key,
 * removed only once the server has answered), then the reading queue into
 * `/devices/me/report`, batch by batch, then (only under the person's
 * activity-sharing consent) the hourly activity summaries.
 */
class Syncer(private val deps: CareDependencies) {
    /** The carer may have changed the fall settings, the heart-rate range or the upload interval. */
    private fun refreshSettings() {
        when (val me = deps.api.me()) {
            is ApiOutcome.Ok -> {
                deps.fallSettings = me.value.fall
                deps.readingSettings = me.value.readings
                deps.profile = me.value.profile
                deps.speaker.setRate(me.value.profile.speechRate)
                deps.speaker.setVolume(me.value.profile.volume)
                deps.textScale.value = TextScale.clamp(me.value.profile.textScale)
                deps.applyServerSos(me.value.sos)
                deps.activitySharing?.setSharing(me.value.activity.sharing)
            }
            else -> {}   // keep the last known settings; the defaults until the first answer
        }
    }

    /**
     * Send every due urgent event, oldest first. Each is removed on any definite
     * answer from the server (success or a refusal such as 404 or 409: the server
     * remembers refusals under the key too). It stays, with a longer wait, when
     * the server could not be reached. Returns false when the link is down.
     * One drain at a time (the service and this worker both drain): two at once could send the
     * same event twice in parallel or one event ahead of an older one (D-092).
     */
    @Synchronized
    /** One pass over the outbox, one at a time (OutboxDrain). */
    fun drainOutbox(): Boolean = care.ira.watch.outbox.OutboxDrain.pass(deps.outbox, object : care.ira.watch.outbox.OutboxDrain.Handler {
        override fun send(event: care.ira.watch.outbox.UrgentEvent): ApiOutcome<String> {
            // C-20.b: which event went, which attempt, and how far from its own due time. No body, no
            // person: the kind, the key's first 8 characters and the queue's kinds only.
            val now = deps.clock.nowMillis()
            runCatching {
                android.util.Log.i(OUTBOX_TAG, "send kind=${event.kind} key=${event.idempotencyKey.take(8)} attempts=${event.attempts} " +
                    "dueInMs=${if (event.nextAttemptAt == 0L) 0 else event.nextAttemptAt - now} " +
                    "queue=${deps.outbox.pending().joinToString(",") { it.kind + ":" + it.attempts }}")
            }
            return deps.api.sendUrgent(event.path, event.body, event.idempotencyKey)
        }
        override fun delivered(event: care.ira.watch.outbox.UrgentEvent, body: String) {
            care.ira.watch.core.WearEvents.record(care.ira.watch.core.WearEvents.URGENT_DELIVERED)
            deps.onUrgentDelivered(event, body)
        }
        override fun refused(event: care.ira.watch.outbox.UrgentEvent, status: Int) = deps.onUrgentRefused(event, status)
        override fun waiting(event: care.ira.watch.outbox.UrgentEvent) {
            care.ira.watch.core.WearEvents.record(care.ira.watch.core.WearEvents.URGENT_WAITING)
            deps.onUrgentWaiting(event)
        }
        override fun unauthorised() = deps.onUnauthorised()
    })

    fun syncOnce(): SyncResult {
        if (!drainOutbox()) return SyncResult.Offline
        refreshSettings()
        var sentAnything = false
        while (true) {
            val batch = deps.queue.peek(500)
            val state = deps.deviceState()
            if (batch.isEmpty() && !sentAnything) {
                // Nothing queued: still tell the server the watch is alive and its state.
                return when (deps.api.report(DeviceReport(emptyList(), state.battery, state.onWrist, state.permission, state.appVersion,
                    state.outboxPending, state.microphone, state.talkLastError, state.talkLastErrorAt))) {
                    is ApiOutcome.Ok -> { deps.activitySharing?.sync(deps.clock.nowMillis()); SyncResult.NothingToSend }
                    is ApiOutcome.Offline -> SyncResult.Offline
                    is ApiOutcome.Unauthorised -> { deps.onUnauthorised(); SyncResult.Unauthorised }
                    is ApiOutcome.Failed -> SyncResult.Offline
                }
            }
            if (batch.isEmpty()) {
                // Last, and only under consent: the hourly activity summaries (ActivitySharing).
                deps.activitySharing?.sync(deps.clock.nowMillis())
                return SyncResult.Done
            }
            when (deps.api.report(DeviceReport(batch, state.battery, state.onWrist, state.permission, state.appVersion,
                    state.outboxPending, state.microphone, state.talkLastError, state.talkLastErrorAt))) {
                is ApiOutcome.Ok -> { deps.queue.drop(batch.size); sentAnything = true }
                is ApiOutcome.Offline -> return SyncResult.Offline
                is ApiOutcome.Unauthorised -> { deps.onUnauthorised(); return SyncResult.Unauthorised }
                is ApiOutcome.Failed -> return SyncResult.Offline
            }
        }
    }
}
