package care.ira.watch.ui

/**
 * Android's battery saver can stop a background app; IRA asks once, in plain words, to be left running
 * (R1, REQUEST_IGNORE_BATTERY_OPTIMIZATIONS). Once: the system remembers the answer and nagging an older
 * person for a setting is not kind. Whether the exemption was granted goes up in every report.
 */
object BatteryOptimisation {
    const val WORDS = "One more thing: the watch may ask whether to keep IRA running in the background. Choose Allow, so IRA can still notice a fall and hear your Help button."
    const val ASKED_KEY = "battery_optimisation_asked"
    fun shouldAsk(ignored: Boolean?, askedBefore: Boolean): Boolean = ignored == false && !askedBefore
}
