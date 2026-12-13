package care.ira.watch.checkin

import java.io.File

/**
 * A Help press waiting on "Do you need help?" (HelpConfirm), kept on disk for the seconds of the question,
 * so a process that dies in the window still sends the request when it starts again. It holds how the press
 * came ("button") and when: nothing about the person. Anything unreadable is read as a press from the
 * button: a damaged file must never swallow a request for help.
 */
class PendingHelp(private val file: File) {
    @Synchronized
    fun mark(via: String, atMillis: Long) {
        runCatching {
            file.parentFile?.mkdirs()
            val tmp = File(file.parentFile, file.name + ".tmp")
            tmp.writeText("$via\n$atMillis\n")
            if (!tmp.renameTo(file)) { file.writeText("$via\n$atMillis\n"); tmp.delete() }
        }
    }

    @Synchronized
    fun clear() {
        runCatching { file.delete() }
    }

    /** The waiting press's `via`, removing it; null when none waits. */
    @Synchronized
    fun take(): String? {
        if (!file.exists()) return null
        val via = runCatching { file.readLines().firstOrNull()?.trim() }.getOrNull()
        clear()
        return via?.takeIf { it in KNOWN } ?: HelpConfirm.VIA_BUTTON
    }

    companion object {
        const val FILE_NAME = "help_pending.txt"
        private val KNOWN = setOf("button", "voice", "fall")
    }
}
