package care.ira.probe

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.util.Log
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/**
 * IRA sensor probe (docs/hardware/REFERENCE_WATCH_PROBE.md). One screen of large buttons, run in
 * order. Every result is kept, so tests can be run across a reboot and an 8-hour wait, and
 * "Write report" puts them all in one JSON file with no personal data: no serial number, IMEI,
 * account, location or recording.
 */
class ProbeActivity : Activity() {
    private lateinit var store: Store
    private lateinit var log: TextView
    private val main = Handler(Looper.getMainLooper())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = Store(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24, 24, 24, 48) }
        fun button(label: String, action: () -> Unit) = col.addView(Button(this).apply {
            text = label; textSize = 16f; setOnClickListener { action() }
        }, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        log = TextView(this).apply { textSize = 13f }
        button("1. Permissions") { askPermissions() }
        button("2. Sensors (2 min)") { runSensors() }
        button("3. Heart rate (30 s, worn)") { runHeartRate() }
        button("4. Microphone (3 s)") { runMicrophone() }
        button("5. Speaker tone") { runSpeaker() }
        button("I heard the tone") { store.putBool("speaker_heard", true); say("Speaker: heard") }
        button("I did not hear it") { store.putBool("speaker_heard", false); say("Speaker: NOT heard") }
        button("6. Start 8-hour background test") { startSurvival() }
        button("7. Write report") { writeReport() }
        col.addView(log)
        setContentView(ScrollView(this).apply { addView(col) })
        say(bootStatus())
    }

    private fun say(line: String) {
        main.post { log.append(line + "\n") }
        Log.i("IraProbe", line)
    }

    private fun askPermissions() {
        val wanted = mutableListOf(Manifest.permission.BODY_SENSORS, Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= 33) wanted += Manifest.permission.POST_NOTIFICATIONS
        requestPermissions(wanted.toTypedArray(), 1)
    }

    private fun granted(p: String) = checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED

    // ---- 2. sensors -------------------------------------------------------------------------

    private fun sensorManager() = getSystemService(Context.SENSOR_SERVICE) as SensorManager

    /** Each sensor at 50 Hz for 60 s, then as fast as it goes for 60 s; accelerometer and gyroscope together. */
    private fun runSensors() {
        val sm = sensorManager()
        val acc = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        val gyr = sm.getDefaultSensor(Sensor.TYPE_GYROSCOPE)
        store.putBool("acc_present", acc != null)
        store.putBool("gyro_present", gyr != null)
        acc?.let { store.putString("acc_range_ms2", it.maximumRange.toString()); store.putString("acc_name", "${it.vendor} ${it.name}") }
        gyr?.let { store.putString("gyro_name", "${it.vendor} ${it.name}") }
        say("Accelerometer: ${acc?.name ?: "NONE"}; gyroscope: ${gyr?.name ?: "NONE"}. Measuring, keep still or wear it…")
        val sensors = listOfNotNull(acc, gyr)
        if (sensors.isEmpty()) return
        measure(sensors, 20_000, "50hz") {
            measure(sensors, SensorManager.SENSOR_DELAY_FASTEST, "fastest") { say("Sensors done.") }
        }
    }

    private fun measure(sensors: List<Sensor>, periodUs: Int, label: String, then: () -> Unit) {
        val thread = HandlerThread("probe-$label").apply { start() }
        val times = sensors.associateWith { mutableListOf<Long>() }
        val listener = object : SensorEventListener {
            override fun onSensorChanged(e: SensorEvent) { synchronized(times) { times[e.sensor]?.add(e.timestamp) } }
            override fun onAccuracyChanged(s: Sensor?, a: Int) {}
        }
        val sm = sensorManager()
        sensors.forEach { sm.registerListener(listener, it, periodUs, Handler(thread.looper)) }
        main.postDelayed({
            sm.unregisterListener(listener)
            thread.quitSafely()
            synchronized(times) {
                for ((s, t) in times) {
                    // The first 2 s are dropped: many sensors settle their rate after registration.
                    val settled = t.sorted().let { all -> if (all.isEmpty()) all else all.filter { it >= all.first() + 2_000_000_000L } }
                    val r = RateStats.of(settled)
                    val key = (if (s.type == Sensor.TYPE_ACCELEROMETER) "acc_" else "gyro_") + label
                    store.putString(key, "${r.events},${r.seconds},${r.meanHz},${r.maxGapMs},${r.gapsOver40Ms}")
                    say("${s.name} at $label: ${"%.2f".format(r.meanHz)} Hz, longest gap ${"%.1f".format(r.maxGapMs)} ms, ${r.gapsOver40Ms} gaps over 40 ms")
                }
            }
            then()
        }, 62_000L)
    }

    // ---- 3. heart rate and SpO2 -------------------------------------------------------------

    private fun runHeartRate() {
        val sm = sensorManager()
        val hr = sm.getDefaultSensor(Sensor.TYPE_HEART_RATE)
        // There is no public SpO2 sensor type; a maker that exposes one names it in its type string.
        val spo2 = sm.getSensorList(Sensor.TYPE_ALL).filter { s ->
            listOf("spo2", "oxygen", "oximet").any { s.stringType.lowercase().contains(it) || s.name.lowercase().contains(it) }
        }
        store.putBool("hr_present", hr != null)
        store.putString("spo2_sensors", spo2.joinToString("|") { "${it.stringType}:${it.name}" })
        if (hr == null || !granted(Manifest.permission.BODY_SENSORS)) {
            say("Heart rate: ${if (hr == null) "no sensor exposed to apps" else "permission not granted"}; SpO2 types: ${spo2.size}")
            return
        }
        var readings = 0
        var nonZero = 0
        val listener = object : SensorEventListener {
            override fun onSensorChanged(e: SensorEvent) { readings++; if (e.values.isNotEmpty() && e.values[0] > 0f) nonZero++ }
            override fun onAccuracyChanged(s: Sensor?, a: Int) {}
        }
        sm.registerListener(listener, hr, SensorManager.SENSOR_DELAY_NORMAL)
        say("Heart rate: measuring for 30 s; wear the watch…")
        main.postDelayed({
            sm.unregisterListener(listener)
            store.putString("hr_readings", "$readings,$nonZero")
            say("Heart rate: $readings readings, $nonZero above zero; SpO2 types exposed: ${spo2.size}")
        }, 30_000L)
    }

    // ---- 4. microphone (level only; nothing is kept) ----------------------------------------

    private fun runMicrophone() {
        if (!granted(Manifest.permission.RECORD_AUDIO)) { say("Microphone: permission not granted"); return }
        Thread {
            val rate = 16_000
            val min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            if (min <= 0) { store.putBool("mic_ok", false); say("Microphone: 16 kHz mono not supported"); return@Thread }
            val rec = try {
                AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, min * 4)
            } catch (e: SecurityException) { null }
            if (rec == null || rec.state != AudioRecord.STATE_INITIALIZED) {
                store.putBool("mic_ok", false); say("Microphone: could not be opened"); rec?.release(); return@Thread
            }
            val buf = ShortArray(rate * 3)
            var got = 0
            rec.startRecording()
            val end = SystemClock.elapsedRealtime() + 3_200
            while (got < buf.size && SystemClock.elapsedRealtime() < end) {
                val n = rec.read(buf, got, minOf(1024, buf.size - got))
                if (n < 0) break
                got += n
            }
            rec.stop(); rec.release()
            val level = Level.of(buf, got)
            buf.fill(0)
            // Some signal is needed: a microphone that returns only zeros is blocked or absent.
            val ok = got >= rate * 2 && level.peak > 0
            store.putBool("mic_ok", ok)
            store.putString("mic_level", "$got,${level.rms},${level.peak}")
            say("Microphone: $got samples, RMS ${"%.1f".format(level.rms)}, peak ${level.peak}: ${if (ok) "OK" else "FAIL"}")
        }.start()
    }

    // ---- 5. speaker ---------------------------------------------------------------------------

    private fun runSpeaker() {
        Thread {
            val rate = 16_000
            val samples = ShortArray(rate * 3 / 2) { i -> (Math.sin(2 * Math.PI * 1000 * i / rate) * 12_000).toInt().toShort() }
            val track = AudioTrack.Builder()
                .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setTransferMode(AudioTrack.MODE_STATIC)
                .setBufferSizeInBytes(samples.size * 2)
                .build()
            track.write(samples, 0, samples.size)
            track.play()
            val played = track.playState == AudioTrack.PLAYSTATE_PLAYING
            store.putBool("speaker_played", played)
            say("Speaker: tone ${if (played) "playing" else "did NOT start"}. Did you hear it? Tap the answer.")
            SystemClock.sleep(1_800)
            track.release()
        }.start()
    }

    // ---- 6. background survival and the reboot check -----------------------------------------

    private fun startSurvival() {
        store.survival = Survival(System.currentTimeMillis(), System.currentTimeMillis(), 0, 0)
        SurvivalService.start(this)
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        store.putBool("battery_optimisation_ignored", pm.isIgnoringBatteryOptimizations(packageName))
        say("Background test started. Leave the watch alone for 8 hours (screen off, not charging), then open the probe and write the report.")
    }

    /** When the watch last booted, and whether the probe was started by it. */
    private fun bootStatus(): String {
        val bootAt = System.currentTimeMillis() - SystemClock.elapsedRealtime()
        val received = store.long("boot_received_at")
        val ok = received != null && received >= bootAt - 5_000
        store.putBool("auto_start_seen", ok)
        return if (received == null) "Reboot check: not seen yet. Restart the watch once, then open the probe again."
        else "Reboot check: ${if (ok) "the probe was started after the last boot" else "NOT started after the last boot"}"
    }

    // ---- 7. report ------------------------------------------------------------------------------

    private fun rate(key: String): RateStats? = store.string(key)?.split(",")?.let {
        RateStats(it[0].toInt(), it[1].toDouble(), it[2].toDouble(), it[3].toDouble(), it[4].toInt())
    }

    private fun writeReport() {
        say(bootStatus())
        val acc50 = rate("acc_50hz"); val accFast = rate("acc_fastest")
        val gyr50 = rate("gyro_50hz"); val gyrFast = rate("gyro_fastest")
        val range = store.string("acc_range_ms2")?.toDoubleOrNull()
        val survival = store.survival
        val v = Verdicts(
            accelerometer = store.bool("acc_present"),
            accelerometerRate = acc50?.meetsFallModel,
            accelerometerRange = range?.let { it >= ProbeLogic.MIN_ACCEL_RANGE_MS2 },
            gyroscope = store.bool("gyro_present"),
            gyroscopeRate = gyr50?.meetsFallModel,
            microphone = store.bool("mic_ok"),
            speaker = store.bool("speaker_heard"),
            autoStartAfterReboot = store.bool("auto_start_seen"),
            backgroundSurvival = survival?.passed,
        )
        val now = Date()
        val iso = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.ROOT).apply { timeZone = TimeZone.getTimeZone("UTC") }
        val j = Json().obj {
            put("report", "ira-sensor-probe")
            put("probe_version", "0.1.0")
            put("written_at", iso.format(now))
            obj("device") {
                put("manufacturer", Build.MANUFACTURER); put("model", Build.MODEL); put("hardware", Build.HARDWARE)
                put("board", Build.BOARD); put("android", Build.VERSION.RELEASE); put("sdk", Build.VERSION.SDK_INT)
                put("soc", if (Build.VERSION.SDK_INT >= 31) Build.SOC_MODEL else null)
            }
            obj("sensors") {
                arr("all") {
                    sensorManager().getSensorList(Sensor.TYPE_ALL).forEach { s ->
                        obj {
                            put("type", s.stringType); put("name", s.name); put("vendor", s.vendor)
                            put("max_rate_hz", if (s.minDelay > 0) 1_000_000.0 / s.minDelay else null)
                            put("max_range", s.maximumRange); put("resolution", s.resolution); put("wake_up", s.isWakeUpSensor)
                        }
                    }
                }
                fun stats(k: String, r: RateStats?) = obj(k) {
                    put("events", r?.events); put("seconds", r?.seconds); put("mean_hz", r?.meanHz)
                    put("max_gap_ms", r?.maxGapMs); put("gaps_over_40ms", r?.gapsOver40Ms)
                }
                stats("accelerometer_at_50hz", acc50); stats("accelerometer_fastest", accFast)
                stats("gyroscope_at_50hz", gyr50); stats("gyroscope_fastest", gyrFast)
                put("accelerometer_range_ms2", range)
                put("heart_rate_exposed", store.bool("hr_present"))
                put("heart_rate_readings", store.string("hr_readings"))
                put("spo2_types_exposed", store.string("spo2_sensors"))
            }
            obj("audio") {
                put("microphone_level", store.string("mic_level"))
                put("speaker_started", store.bool("speaker_played"))
                put("speaker_heard_by_tester", store.bool("speaker_heard"))
            }
            obj("background") {
                put("auto_start_after_reboot", store.bool("auto_start_seen"))
                put("boot_action", store.string("boot_action"))
                put("battery_optimisation_ignored", store.bool("battery_optimisation_ignored"))
                put("hours", survival?.hours); put("heartbeats", survival?.beats)
                put("longest_gap_minutes", survival?.longestGapMs?.let { it / 60_000.0 })
            }
            obj("verdicts") {
                put("accelerometer_present", v.accelerometer); put("accelerometer_50hz_no_gap_over_40ms", v.accelerometerRate)
                put("accelerometer_range_at_least_8g", v.accelerometerRange); put("gyroscope_present", v.gyroscope)
                put("gyroscope_50hz_no_gap_over_40ms", v.gyroscopeRate); put("microphone", v.microphone)
                put("speaker", v.speaker); put("auto_start_after_reboot", v.autoStartAfterReboot)
                put("background_8_hours", v.backgroundSurvival); put("acceptable_for_pilot", v.acceptable)
            }
        }.toString()
        val dir = getExternalFilesDir(null) ?: filesDir
        val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.ROOT).format(now)
        val file = File(dir, "ira_probe_report_$stamp.json")
        file.writeText(j)
        say("Report written: ${file.absolutePath}")
        say("Acceptable for the pilot: ${v.acceptable}")
        Log.i("IraProbeReport", j)
    }
}
