package care.ira.watch.debug

import android.app.ActivityManager
import android.app.usage.UsageStatsManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.PowerManager
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyInfo
import android.security.keystore.KeyProperties
import android.util.Log
import android.view.accessibility.AccessibilityManager
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import care.ira.watch.BuildConfig
import kotlinx.serialization.builtins.ListSerializer
import java.io.File
import java.security.KeyStore
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.concurrent.TimeUnit
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.SecretKeyFactory

/**
 * Debug builds only: the device-diagnostics command (docs/device/GALAXY_WATCH4_TEST_GUIDE.md).
 *
 *   start:  am broadcast -n care.ira.watch.debug/care.ira.watch.debug.DiagnosticsReceiver
 *             -a care.ira.watch.debug.DIAGNOSTICS --es cmd start
 *           notes the start time and the battery, and samples the battery every 15 minutes from then on;
 *   report: the same with --es cmd report
 *           measures the accelerometer and gyroscope at 50 Hz for 5 s, then writes
 *           Android/data/care.ira.watch.debug/files/ira_diagnostics_<time>.json and logs it under the
 *           tag IraDiagnostics.
 *
 * The report holds no personal data (see [DeviceDiagnostics]). Exported so the shell can reach it;
 * it exists in `src/debug` alone, so no release build has it.
 */
class DiagnosticsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != ACTION) return
        when (intent.getStringExtra(EXTRA_CMD) ?: CMD_REPORT) {
            CMD_START -> start(context)
            CMD_REPORT -> {
                val pending = goAsync()
                Thread {
                    try { report(context) } catch (e: Exception) { Log.w(TAG, "report failed: ${e.javaClass.simpleName}") }
                    finally { pending.finish() }
                }.start()
            }
        }
    }

    private fun start(context: Context) {
        val prefs = prefs(context)
        prefs.edit().putLong(KEY_STARTED, System.currentTimeMillis()).putString(KEY_SAMPLES, "[]").apply()
        WearLog.clear(context)
        addSample(context)
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(
            WORK, ExistingPeriodicWorkPolicy.UPDATE, PeriodicWorkRequestBuilder<BatterySampler>(15, TimeUnit.MINUTES).build())
        Log.i(TAG, "diagnostics started")
    }

    private fun report(context: Context) {
        addSample(context)
        val prefs = prefs(context)
        val started = prefs.getLong(KEY_STARTED, 0L).takeIf { it > 0 }
        val samples = samples(context)
        val sm = context.getSystemService(SensorManager::class.java)
        val all = sm.getSensorList(Sensor.TYPE_ALL)
        val rates = measure(sm, listOfNotNull(sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER), sm.getDefaultSensor(Sensor.TYPE_GYROSCOPE)))
        val am = context.getSystemService(AudioManager::class.java)
        val inputs = am.getDevices(AudioManager.GET_DEVICES_INPUTS).map { it.type }
        val outputs = am.getDevices(AudioManager.GET_DEVICES_OUTPUTS).map { it.type }
        val exits = context.getSystemService(ActivityManager::class.java)
            .getHistoricalProcessExitReasons(context.packageName, 0, 50)
            .map { ExitRecord(it.timestamp, DeviceDiagnostics.reasonName(it.reason), it.importance) }
        val battery = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val pm = context.getSystemService(PowerManager::class.java)
        val usage = context.getSystemService(UsageStatsManager::class.java)
        val a11y = context.getSystemService(AccessibilityManager::class.java)
        val iso = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.ROOT).apply { timeZone = TimeZone.getTimeZone("UTC") }

        val report = DiagnosticsReport(
            writtenAt = iso.format(Date()),
            device = mapOf(
                "manufacturer" to Build.MANUFACTURER, "model" to Build.MODEL, "android" to Build.VERSION.RELEASE,
                "sdk" to Build.VERSION.SDK_INT.toString(), "hardware" to Build.HARDWARE,
                "soc" to if (Build.VERSION.SDK_INT >= 31) Build.SOC_MODEL else null,
            ),
            appVersion = "${BuildConfig.VERSION_NAME} (${BuildConfig.PLATFORM})",
            sensors = all.map { SensorInfo(it.stringType, it.name, it.vendor, DeviceDiagnostics.maxRateHz(it.minDelay), it.maximumRange, it.isWakeUpSensor) },
            accelerometerAt50Hz = rates[Sensor.TYPE_ACCELEROMETER],
            gyroscopeAt50Hz = rates[Sensor.TYPE_GYROSCOPE],
            heartRateSensor = sm.getDefaultSensor(Sensor.TYPE_HEART_RATE) != null,
            microphone = mapOf(
                "feature_declared" to context.packageManager.hasSystemFeature(PackageManager.FEATURE_MICROPHONE),
                "builtin_mic_listed" to (AudioDeviceInfo.TYPE_BUILTIN_MIC in inputs),
            ),
            speaker = mapOf(
                "feature_declared" to context.packageManager.hasSystemFeature(PackageManager.FEATURE_AUDIO_OUTPUT),
                "builtin_speaker_listed" to (AudioDeviceInfo.TYPE_BUILTIN_SPEAKER in outputs),
            ),
            keystore = keystore(context),
            accessibility = mapOf(
                "enabled" to a11y.isEnabled,
                "touch_exploration" to a11y.isTouchExplorationEnabled,
            ),
            battery = mapOf(
                "percent_now" to battery?.let { b ->
                    val level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
                    val scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
                    if (level >= 0 && scale > 0) (level * 100 / scale).toString() else null
                },
                "charging_now" to (battery?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0).toString(),
            ),
            batteryDrain = DeviceDiagnostics.drainPerHour(samples),
            batterySamples = samples.size,
            startedAt = started?.let { iso.format(Date(it)) },
            exitsSinceStart = DeviceDiagnostics.exitSummary(exits, started ?: 0L),
            backgroundKillsSinceStart = DeviceDiagnostics.backgroundKills(exits, started ?: 0L),
            ignoringBatteryOptimisations = pm.isIgnoringBatteryOptimizations(context.packageName),
            standbyBucket = usage?.appStandbyBucket,
            wearEvents = started?.let { WearLog.summary(WearLog.events(context), samples, it, System.currentTimeMillis()) },
        )
        val text = DeviceDiagnostics.json.encodeToString(DiagnosticsReport.serializer(), report)
        val dir = context.getExternalFilesDir(null) ?: context.filesDir
        val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(Date())
        val file = File(dir, "ira_diagnostics_$stamp.json")
        file.writeText(text)
        Log.i(TAG, "written ${file.absolutePath}")
        text.lineSequence().forEach { Log.i(TAG, it) }
    }

    /** Each sensor asked for 50 Hz for 5 s; the first second is dropped while the rate settles. */
    private fun measure(sm: SensorManager, sensors: List<Sensor>): Map<Int, MeasuredRate?> {
        if (sensors.isEmpty()) return emptyMap()
        val thread = HandlerThread("ira-diagnostics").apply { start() }
        val times = sensors.associate { it.type to mutableListOf<Long>() }
        val listener = object : SensorEventListener {
            override fun onSensorChanged(e: SensorEvent) { synchronized(times) { times[e.sensor.type]?.add(e.timestamp) } }
            override fun onAccuracyChanged(s: Sensor?, a: Int) {}
        }
        sensors.forEach { sm.registerListener(listener, it, 20_000, Handler(thread.looper)) }
        Thread.sleep(6_000)
        sm.unregisterListener(listener)
        thread.quitSafely()
        return synchronized(times) {
            times.mapValues { (_, t) ->
                val sorted = t.sorted()
                DeviceDiagnostics.measuredRate(if (sorted.isEmpty()) sorted else sorted.filter { it >= sorted.first() + 1_000_000_000L })
            }
        }
    }

    /** Whether a key made in the Android Keystore lives in secure hardware (C-19.b), using a throwaway key. */
    private fun keystore(context: Context): Map<String, String?> {
        val alias = "ira-diagnostics-probe"
        return try {
            val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
            gen.init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
            val key: SecretKey = gen.generateKey()
            val info = SecretKeyFactory.getInstance(key.algorithm, "AndroidKeyStore").getKeySpec(key, KeyInfo::class.java) as KeyInfo
            val level = if (Build.VERSION.SDK_INT >= 31) when (info.securityLevel) {
                KeyProperties.SECURITY_LEVEL_STRONGBOX -> "STRONGBOX"
                KeyProperties.SECURITY_LEVEL_TRUSTED_ENVIRONMENT -> "TRUSTED_ENVIRONMENT"
                KeyProperties.SECURITY_LEVEL_SOFTWARE -> "SOFTWARE"
                else -> "UNKNOWN_SECURE"
            } else legacyLevel(info)
            mapOf("test_key_security_level" to level,
                "strongbox_feature" to context.packageManager.hasSystemFeature(PackageManager.FEATURE_STRONGBOX_KEYSTORE).toString())
        } catch (e: Exception) {
            mapOf("test_key_security_level" to null, "error" to e.javaClass.simpleName)
        } finally {
            runCatching { KeyStore.getInstance("AndroidKeyStore").apply { load(null) }.deleteEntry(alias) }
        }
    }

    @Suppress("DEPRECATION")
    private fun legacyLevel(info: KeyInfo): String = if (info.isInsideSecureHardware) "SECURE_HARDWARE" else "SOFTWARE"

    /** The battery sampler: every 15 minutes while diagnostics run (WorkManager survives restarts). */
    class BatterySampler(context: Context, params: WorkerParameters) : Worker(context, params) {
        override fun doWork(): Result { addSample(applicationContext); return Result.success() }
    }

    companion object {
        const val TAG = "IraDiagnostics"
        const val ACTION = "care.ira.watch.debug.DIAGNOSTICS"
        const val EXTRA_CMD = "cmd"
        const val CMD_START = "start"
        const val CMD_REPORT = "report"
        private const val WORK = "ira-diagnostics-battery"
        private const val KEY_STARTED = "started_at"
        private const val KEY_SAMPLES = "battery_samples"
        /** A day at one sample per 15 minutes, with room to spare. */
        private const val MAX_SAMPLES = 200
        private val listSerializer = ListSerializer(BatterySample.serializer())

        private fun prefs(context: Context) = context.getSharedPreferences("ira_diagnostics", Context.MODE_PRIVATE)

        fun samples(context: Context): List<BatterySample> =
            runCatching { DeviceDiagnostics.json.decodeFromString(listSerializer, prefs(context).getString(KEY_SAMPLES, "[]") ?: "[]") }
                .getOrDefault(emptyList())

        @Synchronized
        fun addSample(context: Context) {
            val b = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) ?: return
            val level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
            val scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
            if (level < 0 || scale <= 0) return
            val sample = BatterySample(System.currentTimeMillis(), level * 100 / scale, b.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0)
            val next = (samples(context) + sample).takeLast(MAX_SAMPLES)
            prefs(context).edit().putString(KEY_SAMPLES, DeviceDiagnostics.json.encodeToString(listSerializer, next)).apply()
        }
    }
}
