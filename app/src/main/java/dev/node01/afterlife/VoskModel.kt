package dev.node01.afterlife

import java.io.File
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.zip.ZipInputStream

/**
 * Vosk's small English model, kept in the app's own storage. Downloaded once
 * (about 40 MB) the first time it is wanted; after that hands-free English is
 * recognized on the phone and never leaves it.
 */
object VoskModel {
    const val NAME = "vosk-model-small-en-us-0.15"
    private const val URL_ZIP = "https://alphacephei.com/vosk/models/$NAME.zip"

    /** The model's folder under [filesDir], downloading it first if it is not there. Blocks: not on the main thread. */
    fun folder(filesDir: File): File {
        val dir = File(filesDir, NAME)
        if (dir.isDirectory) return dir
        val tmp = File(filesDir, "$NAME.part").apply { deleteRecursively() }
        val conn = URL(URL_ZIP).openConnection() as HttpURLConnection
        conn.connectTimeout = 15_000
        conn.readTimeout = 30_000
        try {
            if (conn.responseCode != 200) throw IOException("model download: HTTP ${conn.responseCode}")
            conn.inputStream.use { unzip(it, tmp) }
        } finally {
            conn.disconnect()
        }
        // The zip holds one folder, the model; a half-finished download never looks complete.
        val inner = File(tmp, NAME)
        if (!inner.isDirectory || !inner.renameTo(dir)) throw IOException("model download: unexpected zip layout")
        tmp.deleteRecursively()
        return dir
    }

    /** Unpacks [zip] into [into], refusing any entry that would land outside it. */
    fun unzip(zip: InputStream, into: File) {
        val root = into.canonicalFile
        ZipInputStream(zip.buffered()).use { z ->
            while (true) {
                val e = z.nextEntry ?: break
                val out = File(root, e.name).canonicalFile
                if (!out.path.startsWith(root.path + File.separator)) throw IOException("bad zip entry: ${e.name}")
                if (e.isDirectory) {
                    out.mkdirs()
                } else {
                    out.parentFile?.mkdirs()
                    out.outputStream().use { z.copyTo(it) }
                }
            }
        }
    }
}
