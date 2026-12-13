package care.ira.watch.core

import java.io.File

/**
 * The last crash of the app, as a small record on disk (R1): when, and the exception's class. Never the
 * message or the stack, which can carry a name, a position or words the person said. The next device
 * report carries `last_crash_at` and `last_crash_kind`, so the dashboard can see that the watch restarted
 * and why in one word. [handler] records and then hands the crash to the handler that was there before,
 * so the process still ends and Android restarts the sticky service. Pure Kotlin: tested without a watch.
 */
class CrashRecorder(private val file: File) {
    data class Record(val at: String, val kind: String)

    fun record(nowMillis: Long, error: Throwable) {
        val at = java.time.Instant.ofEpochMilli(nowMillis).toString()
        val kind = (error.javaClass.simpleName.ifEmpty { "Throwable" }).take(80).replace("\"", "")
        runCatching {
            file.parentFile?.mkdirs()
            file.writeText("""{"at":"$at","kind":"$kind"}""")
        }
    }

    fun last(): Record? {
        if (!file.exists()) return null
        val text = runCatching { file.readText() }.getOrNull() ?: return null
        val at = FIELD_AT.find(text)?.groupValues?.get(1) ?: return null
        val kind = FIELD_KIND.find(text)?.groupValues?.get(1) ?: return null
        return Record(at, kind)
    }

    /** The uncaught-exception handler to install: record, then the previous handler (or the thread dies as usual). */
    fun handler(previous: Thread.UncaughtExceptionHandler?, now: () -> Long = { System.currentTimeMillis() }) =
        Thread.UncaughtExceptionHandler { thread, error ->
            runCatching { record(now(), error) }
            previous?.uncaughtException(thread, error)
        }

    companion object {
        private val FIELD_AT = Regex(""""at":"([^"]+)"""")
        private val FIELD_KIND = Regex(""""kind":"([^"]+)"""")
        const val FILE_NAME = "last_crash.json"
    }
}
