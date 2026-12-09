package care.ira.watch.health

import android.content.Context

/** A build without the Samsung Health Sensor SDK: no blood oxygen (D-142). */
object Spo2Meters {
    fun create(@Suppress("UNUSED_PARAMETER") context: Context): Spo2Meter = BloodOxygen.Unavailable
}
