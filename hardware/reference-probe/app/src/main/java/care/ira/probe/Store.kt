package care.ira.probe

import android.content.Context

/** What the probe remembers between runs and reboots: test results, the boot record, heartbeats. */
class Store(context: Context) {
    private val prefs = context.getSharedPreferences("probe", Context.MODE_PRIVATE)

    fun putString(k: String, v: String) = prefs.edit().putString(k, v).apply()
    fun string(k: String): String? = prefs.getString(k, null)
    fun putBool(k: String, v: Boolean) = prefs.edit().putBoolean(k, v).apply()
    fun bool(k: String): Boolean? = if (prefs.contains(k)) prefs.getBoolean(k, false) else null
    fun putLong(k: String, v: Long) = prefs.edit().putLong(k, v).apply()
    fun long(k: String): Long? = if (prefs.contains(k)) prefs.getLong(k, 0) else null

    var survival: Survival?
        get() {
            val start = long("survival_start") ?: return null
            return Survival(start, long("survival_last") ?: start, (long("survival_beats") ?: 0).toInt(), long("survival_gap") ?: 0)
        }
        set(v) {
            if (v == null) {
                prefs.edit().remove("survival_start").remove("survival_last").remove("survival_beats").remove("survival_gap").apply()
            } else {
                prefs.edit().putLong("survival_start", v.startedAtMs).putLong("survival_last", v.lastBeatMs)
                    .putLong("survival_beats", v.beats.toLong()).putLong("survival_gap", v.longestGapMs).commit()
            }
        }
}
