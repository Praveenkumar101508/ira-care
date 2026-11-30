package care.ira.watch.storage

import care.ira.watch.api.Reading
import care.ira.watch.core.Clock
import care.ira.watch.outbox.Outbox
import care.ira.watch.queue.OfflineQueue
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/**
 * When the storage key cannot be used (a broken Keystore), sensitive data is not written to disk
 * in plain text, and an emergency is never lost: Help is still queued, minimised; readings are
 * held in memory until sent.
 */
class DegradedStorageTest {
    private object BrokenKeystore : Sealer {
        override fun seal(plain: ByteArray): ByteArray = throw IllegalStateException("keystore unavailable")
        override fun open(sealed: ByteArray): ByteArray = throw IllegalStateException("keystore unavailable")
    }

    private fun dir(): File = Files.createTempDirectory("ira-degraded").toFile()
    private val clock = object : Clock { override fun nowMillis() = 1_000L }
    private val helpBody = """{"via":"button","note":"I am in the garden at number 14","location":{"latitude":51.5,"longitude":-0.12}}"""

    @Test
    fun `Help is still queued when nothing can be sealed, without where the person is or what they said`() {
        val file = File(dir(), "outbox")
        val outbox = Outbox(file, clock, sealer = BrokenKeystore)
        outbox.enqueue(Outbox.KIND_HELP, "/api/v1/care/devices/me/help", helpBody, "key-1")
        val onDisk = file.readText()
        assertFalse("location on disk", onDisk.contains("51.5") || onDisk.contains("latitude"))
        assertFalse("words on disk", onDisk.contains("garden"))
        val due = outbox.due()
        assertEquals(1, due.size)
        assertEquals("help", due[0].kind)
        assertEquals("key-1", due[0].idempotencyKey)
        assertEquals("""{"via":"button"}""", due[0].body)
        assertTrue(due[0].degraded)
        assertEquals(1, outbox.degradedWrites)
    }

    @Test
    fun `with a working key the event is sealed whole, as before`() {
        val file = File(dir(), "outbox")
        val key = javax.crypto.KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
        val outbox = Outbox(file, clock, sealer = AesGcmSealer { key })
        outbox.enqueue(Outbox.KIND_HELP, "/api/v1/care/devices/me/help", helpBody, "key-2")
        assertFalse(file.readText().contains("garden"))
        val e = outbox.due().single()
        assertEquals(helpBody, e.body)
        assertFalse(e.degraded)
        assertEquals(0, outbox.degradedWrites)
    }

    @Test
    fun `readings are never written unencrypted, and still go out in order`() {
        val file = File(dir(), "readings")
        val q = OfflineQueue(file, sealer = BrokenKeystore)
        val rs = (1..3).map { Reading("heart_rate", 70.0 + it, "2026-11-25T08:0$it:00Z", "bpm") }
        q.append(rs)
        assertFalse("health data on disk in plain text", file.exists() && file.readText().contains("heart_rate"))
        assertEquals(3, q.heldInMemory)
        assertEquals(rs, q.peek())
        q.drop(2)
        assertEquals(listOf(rs[2]), q.peek())
        assertEquals(1, q.size())
    }

    @Test
    fun `plain lines written by an earlier version are still read`() {
        val file = File(dir(), "outbox")
        file.writeText(LineCodec.PLAIN + """{"idempotencyKey":"old","kind":"help","path":"/p","body":"{}","createdAt":1}""" + "\n")
        assertEquals("old", Outbox(file, clock, sealer = BrokenKeystore).due().single().idempotencyKey)
    }

    private class SwitchableSealer : Sealer {
        private val key = javax.crypto.KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
        private val real = AesGcmSealer { key }
        var broken = false
        override fun seal(plain: ByteArray): ByteArray = if (broken) throw IllegalStateException("keystore unavailable") else real.seal(plain)
        override fun open(sealed: ByteArray): ByteArray = real.open(sealed)
    }

    private val positionBody = """{"latitude":51.5012,"longitude":-0.1245,"accuracy_m":12.0,"recorded_at":"2026-11-30T05:00:00Z"}"""

    @Test
    fun `a late position is never written in clear when nothing can be sealed, and the Help still is, minimised`() {
        val file = File(dir(), "outbox")
        val outbox = Outbox(file, clock, sealer = BrokenKeystore)
        outbox.enqueue(Outbox.KIND_HELP, "/api/v1/care/devices/me/help", helpBody, "key-help")
        outbox.enqueue(Outbox.KIND_HELP_LOCATION, "/api/v1/care/devices/me/help/location", positionBody, "key-pos")
        val onDisk = file.readText()
        assertFalse("coordinates on disk", onDisk.contains("51.50") || onDisk.contains("-0.12") || onDisk.contains("latitude"))
        assertEquals(listOf("help"), outbox.pending().map { it.kind })
        assertEquals(2, outbox.degradedWrites)
    }

    @Test
    fun `a sealed position is not rewritten in clear when the key breaks later`() {
        val file = File(dir(), "outbox")
        val sealer = SwitchableSealer()
        val outbox = Outbox(file, clock, sealer = sealer)
        val help = outbox.enqueue(Outbox.KIND_HELP, "/api/v1/care/devices/me/help", helpBody, "key-help")
        outbox.enqueue(Outbox.KIND_HELP_LOCATION, "/api/v1/care/devices/me/help/location", positionBody, "key-pos")
        assertEquals(2, outbox.pending().size)
        sealer.broken = true
        outbox.failed(help.idempotencyKey, "server answered 503")   // rewrites the whole file
        val onDisk = file.readText()
        assertFalse("coordinates on disk", onDisk.contains("51.50") || onDisk.contains("latitude"))
        assertFalse("words on disk", onDisk.contains("garden"))
        assertEquals(listOf("help"), outbox.pending().map { it.kind })
    }

    @Test
    fun `negative control - with a working key the late position is kept, sealed`() {
        val file = File(dir(), "outbox")
        val outbox = Outbox(file, clock, sealer = SwitchableSealer())
        outbox.enqueue(Outbox.KIND_HELP_LOCATION, "/api/v1/care/devices/me/help/location", positionBody, "key-pos")
        assertFalse(file.readText().contains("latitude"))
        assertEquals(positionBody, outbox.pending().single().body)
        assertEquals(0, outbox.degradedWrites)
    }

    @Test
    fun `the minimised form drops coordinates wherever they sit in the body`() {
        val e = care.ira.watch.outbox.UrgentEvent("k", Outbox.KIND_HELP, "/p", positionBody, createdAt = 1L)
        val m = Outbox.minimised(e)
        assertFalse(m.body.contains("latitude") || m.body.contains("51.50"))
        assertTrue(m.degraded)
    }
}

class StorageWiringTest {
    @Test
    fun `the app always stores pairing, readings and urgent events through the Keystore sealer`() {
        val deps = File("src/main/java/care/ira/watch/service/CareDependencies.kt").readText()
        assertTrue(deps.contains("private val sealer = care.ira.watch.storage.StorageFaults.wrap(KeystoreKey.sealer())"))
        for (store in listOf("PairingStore(context, sealer)", "OfflineQueue({ readingFiles.current() }, sealer = sealer)",
                             "Outbox({ outboxFiles.current() }, clock, sealer = sealer)")) {
            assertTrue("$store wired with the sealer", deps.contains(store))
        }
    }
}

class StorageFaultReleaseTest {
    @Test
    fun `the release build's StorageFaults hands the Keystore sealer back unchanged and has no switch`() {
        val release = File("src/release/java/care/ira/watch/storage/StorageFaults.kt").readText()
        assertTrue(release.contains("fun wrap(sealer: Sealer): Sealer = sealer"))
        assertFalse(release.contains("failSealing"))
        assertFalse(release.contains("throw"))
        assertFalse(File("src/main/java/care/ira/watch/storage/StorageFaults.kt").exists())
        assertFalse(File("src/release/java/care/ira/watch/debug/StorageFaultReceiver.kt").exists())
        assertFalse(File("src/main/AndroidManifest.xml").readText().contains("StorageFaultReceiver"))
    }
}

