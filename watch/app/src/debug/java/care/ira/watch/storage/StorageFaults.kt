package care.ira.watch.storage

/**
 * Debug builds only: a switch that makes the storage key unusable, so the emulator journey can show
 * what the watch does when the Keystore fails (C-19.c): sealing throws, as a broken Keystore's would;
 * reading what was sealed before still works. Turned on and off by StorageFaultReceiver. The release
 * build's copy of this object (src/release) returns the sealer unchanged and has no switch.
 */
object StorageFaults {
    @Volatile var failSealing: Boolean = false

    fun wrap(sealer: Sealer): Sealer = object : Sealer {
        override fun seal(plain: ByteArray): ByteArray {
            if (failSealing) throw java.security.KeyStoreException("debug storage fault: the storage key is unusable")
            return sealer.seal(plain)
        }

        override fun open(sealed: ByteArray): ByteArray = sealer.open(sealed)
    }
}
