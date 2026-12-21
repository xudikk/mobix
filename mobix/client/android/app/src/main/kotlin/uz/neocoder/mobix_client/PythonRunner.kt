package uz.neocoder.mobix_client

import android.content.Context
import android.system.Os
import android.util.Log
import java.io.File
import java.net.ServerSocket
import java.security.SecureRandom
import java.util.zip.ZipInputStream

/** Unpacks the app's Python (once per version) and runs it on its own thread. */
object PythonRunner {
    private var started: String? = null

    @JvmStatic
    external fun run(home: String, paths: String, code: String): Int

    fun bundled(context: Context): Boolean =
        try {
            context.assets.open("mobix/app.zip").close()
            true
        } catch (e: Exception) {
            false
        }

    @Synchronized
    fun start(context: Context): String {
        started?.let { return it }
        val port = ServerSocket(0).use { it.localPort }
        // Other apps on the phone can reach 127.0.0.1 too: only a client with this code gets the app.
        val token = newToken()
        val address = "127.0.0.1:$port/$token"
        started = address
        Thread({
            try {
                System.loadLibrary("mobixpy")
                Log.i("mobix", "python starting")
                val root = unpack(context)
                val app = File(root, "app")
                Os.setenv("MOBIX_RENDERER", "native", true)
                Os.setenv("MOBIX_NO_LAUNCH", "1", true)
                Os.setenv("MOBIX_PORT", port.toString(), true)
                Os.setenv("MOBIX_TOKEN", token, true)
                Os.setenv("MOBIX_PROJECT_DIR", app.path, true)
                Os.setenv("MOBIX_DATA_DIR", context.filesDir.path, true)
                Os.setenv("HOME", context.filesDir.path, true)
                Os.setenv("TMPDIR", context.cacheDir.path, true)
                val lib = File(root, "python/lib").listFiles()?.firstOrNull { it.name.startsWith("python3") }
                val paths = listOfNotNull(
                    app.path, File(app, "site-packages").path, lib?.path, lib?.let { File(it, "lib-dynload").path }
                ).joinToString(":")
                val code = "import os, runpy, sys; os.chdir(os.environ['MOBIX_PROJECT_DIR']); " +
                    "sys.argv = ['main.py']; runpy.run_path('main.py', run_name='__main__')"
                val rc = run(File(root, "python").path, paths, code)
                Log.i("mobix", "Python exited with $rc")
            } catch (e: Throwable) {
                Log.e("mobix", "Python could not start", e)
            }
        }, "python").start()
        return address
    }

    private fun newToken(): String {
        val chars = "abcdefghjkmnpqrstuvwxyz23456789"
        val random = SecureRandom()
        return (1..16).map { chars[random.nextInt(chars.length)] }.joinToString("")
    }

    /** Copies the zips in assets/mobix to files/mobix/<version> the first time this version runs. */
    private fun unpack(context: Context): File {
        val info = context.packageManager.getPackageInfo(context.packageName, 0)
        @Suppress("DEPRECATION")
        val code = if (android.os.Build.VERSION.SDK_INT >= 28) info.longVersionCode else info.versionCode.toLong()
        val stamp = "$code-${info.lastUpdateTime}"
        val base = File(context.filesDir, "mobix")
        val root = File(base, stamp)
        if (File(root, ".done").exists()) return root
        base.deleteRecursively()
        for ((asset, dir) in listOf("mobix/python.zip" to "python", "mobix/app.zip" to "app")) {
            val dest = File(root, dir)
            ZipInputStream(context.assets.open(asset).buffered()).use { zip ->
                while (true) {
                    val e = zip.nextEntry ?: break
                    val f = File(dest, e.name)
                    if (!f.canonicalPath.startsWith(dest.canonicalPath)) continue
                    if (e.isDirectory) f.mkdirs() else {
                        f.parentFile?.mkdirs()
                        f.outputStream().use { zip.copyTo(it) }
                    }
                }
            }
        }
        File(root, ".done").writeText(stamp)
        return root
    }
}
