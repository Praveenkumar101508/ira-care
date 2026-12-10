package care.ira.testdata.healthconnect

import android.app.Activity
import android.os.Bundle
import android.util.Log
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.metadata.Metadata
import androidx.health.connect.client.units.Percentage
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.temporal.ChronoUnit

/**
 * Writes one fixed set of sample readings for today (emulator only, README.md). The journey's `SAMPLE`
 * in phone_smoke.py holds the same values: 4,321 steps, 30 active minutes, 7 h of sleep (ending with the
 * other readings), heart rate 72 bpm, resting heart rate 58 bpm, blood oxygen 97 %.
 */
class WriteActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        CoroutineScope(Dispatchers.IO).launch {
            try {
                val n = write(HealthConnectClient.getOrCreate(applicationContext))
                Log.i(TAG, "wrote $n")
            } catch (e: Throwable) {
                Log.e(TAG, "failed: ${e.javaClass.simpleName}: ${e.message}")
            } finally {
                runOnUiThread { finish() }
            }
        }
    }

    private suspend fun write(client: HealthConnectClient): Int {
        val zone = ZoneId.systemDefault()
        val now = Instant.now().truncatedTo(ChronoUnit.SECONDS)
        val offset = zone.rules.getOffset(now)
        val midnight = ZonedDateTime.now(zone).truncatedTo(ChronoUnit.DAYS).toInstant()
        // Every reading ends today and in the past: an hour ago, or halfway through today so far just after
        // midnight. Interval readings count for the day they end on (mobile/src/health/healthConnect.ts).
        val end = if (now.minus(1, ChronoUnit.HOURS).isAfter(midnight)) now.minus(1, ChronoUnit.HOURS)
                  else midnight.plusSeconds((now.epochSecond - midnight.epochSecond) / 2)
        val meta = Metadata()
        val records = listOf(
            StepsRecord(startTime = end.minusSeconds(60), startZoneOffset = offset, endTime = end, endZoneOffset = offset,
                count = 4321, metadata = meta),
            ExerciseSessionRecord(startTime = end.minusSeconds(30 * 60), startZoneOffset = offset, endTime = end, endZoneOffset = offset,
                exerciseType = ExerciseSessionRecord.EXERCISE_TYPE_WALKING, metadata = meta),
            SleepSessionRecord(startTime = end.minus(7, ChronoUnit.HOURS), startZoneOffset = offset, endTime = end,
                endZoneOffset = offset, metadata = meta),
            HeartRateRecord(startTime = end.minusSeconds(60), startZoneOffset = offset, endTime = end, endZoneOffset = offset,
                samples = listOf(HeartRateRecord.Sample(end.minusSeconds(30), 72)), metadata = meta),
            RestingHeartRateRecord(time = end, zoneOffset = offset, beatsPerMinute = 58, metadata = meta),
            OxygenSaturationRecord(time = end, zoneOffset = offset, percentage = Percentage(97.0), metadata = meta),
        )
        client.insertRecords(records)
        return records.size
    }

    companion object { const val TAG = "IRA_HC_WRITER" }
}
