package care.ira.watch.pairing

import android.content.Context
import android.content.SharedPreferences
import care.ira.watch.storage.LineCodec
import care.ira.watch.storage.Sealer

/**
 * The device token and ids from pairing, in the app's private preferences, each value sealed
 * with the watch's Keystore key (care/ira/watch/storage). A value stored in plain text by an
 * earlier version is still read, and sealed again at once. Android keeps app-private storage
 * per app and the app is excluded from backup; a revoked token stops working server-side at
 * once, and clearing the app's data unpairs the watch.
 */
class PairingStore(private val prefs: SharedPreferences, private val sealer: Sealer? = null) {
    constructor(context: Context, sealer: Sealer? = null) :
        this(context.getSharedPreferences("care_pairing", Context.MODE_PRIVATE), sealer)

    val token: String? get() = read(KEY_TOKEN)
    val deviceId: String? get() = read(KEY_DEVICE)
    val personId: String? get() = read(KEY_PERSON)
    val isPaired: Boolean get() = token != null
    /** When this wearer's pairing was saved; null for a pairing saved by an earlier version. */
    val pairedAtMillis: Long? get() = prefs.getLong(KEY_PAIRED_AT, -1L).takeIf { it >= 0 }

    fun save(token: String, deviceId: String, personId: String, pairedAtMillis: Long = System.currentTimeMillis()) {
        // commit(), not apply(): the pairing is on disk before the watch acts on it.
        prefs.edit().putString(KEY_TOKEN, LineCodec.encode(sealer, token))
            .putString(KEY_DEVICE, LineCodec.encode(sealer, deviceId))
            .putString(KEY_PERSON, LineCodec.encode(sealer, personId))
            .putLong(KEY_PAIRED_AT, pairedAtMillis).commit()
    }

    fun clear() {
        prefs.edit().clear().commit()
    }

    private fun read(key: String): String? {
        val raw = prefs.getString(key, null) ?: return null
        if (raw.startsWith("s1:") || raw.startsWith("p1:")) return LineCodec.decode(sealer, raw)
        // Plain text from before sealing: read it, and seal it now.
        if (sealer != null) prefs.edit().putString(key, LineCodec.encode(sealer, raw)).commit()
        return raw
    }

    companion object {
        private const val KEY_TOKEN = "device_token"
        private const val KEY_DEVICE = "device_id"
        private const val KEY_PERSON = "person_id"
        private const val KEY_PAIRED_AT = "paired_at_ms"

        /**
         * The code as the server expects it, from what was typed. Keyboards change what is typed:
         * they capitalise the first letter ("Cp1") and put a space after each "." (Galaxy phone
         * and watch keyboards, 8 December 2026). A code never holds a space and always starts
         * with lower-case "cp1", so every space and line break is dropped and the prefix is put
         * back in lower case. The rest is left as typed: its letters are case-sensitive.
         */
        fun normalise(text: String): String {
            val joined = text.filterNot { it.isWhitespace() }
            return if (joined.length >= 4 && joined.substring(0, 4).equals("cp1.", ignoreCase = true)) {
                "cp1." + joined.substring(4)
            } else {
                joined
            }
        }

        /** Pairing codes look like `cp1.<scope>.<SECRET>`: three dot-separated parts. */
        fun looksLikePairingCode(text: String): Boolean {
            val parts = normalise(text).split(".")
            return parts.size == 3 && parts[0] == "cp1" && parts[1].isNotEmpty() && parts[2].length >= 6
        }
    }
}
