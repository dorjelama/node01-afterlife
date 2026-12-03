package dev.node01.afterlife

import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.nio.file.Files
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Test

class VoskModelTest {
    private fun zip(vararg entries: Pair<String, String>): ByteArray {
        val bytes = ByteArrayOutputStream()
        ZipOutputStream(bytes).use { z ->
            for ((name, text) in entries) {
                z.putNextEntry(ZipEntry(name))
                z.write(text.toByteArray())
                z.closeEntry()
            }
        }
        return bytes.toByteArray()
    }

    @Test
    fun unzipsIntoTheFolder() {
        val dir = Files.createTempDirectory("vosk").toFile()
        VoskModel.unzip(zip("m/conf/model.conf" to "x", "m/README" to "hi").inputStream(), dir)
        assertEquals("x", File(dir, "m/conf/model.conf").readText())
        assertEquals("hi", File(dir, "m/README").readText())
        dir.deleteRecursively()
    }

    @Test
    fun refusesAnEntryOutsideTheFolder() {
        val parent = Files.createTempDirectory("vosk").toFile()
        val dir = File(parent, "into").apply { mkdirs() }
        assertThrows(IOException::class.java) {
            VoskModel.unzip(zip("../evil.txt" to "x").inputStream(), dir)
        }
        assertFalse(File(parent, "evil.txt").exists())
        parent.deleteRecursively()
    }
}
