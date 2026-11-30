package care.ira.watch.storage

/**
 * Release builds: the storage sealer is the Keystore's own, unchanged. No storage fault can be
 * injected in a release build; the debug build's copy of this object (src/debug) adds a switch the
 * emulator journey uses to make the key unusable (C-19.c).
 */
object StorageFaults {
    fun wrap(sealer: Sealer): Sealer = sealer
}
