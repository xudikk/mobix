package uz.neocoder.mobix_client

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.media.ExifInterface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.provider.Settings
import android.webkit.MimeTypeMap
import androidx.core.content.FileProvider
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors

/**
 * The phone's camera, files, location and notifications for Python (channel "mobix/phone").
 *
 * Android's own screens do the work (the camera app, the file and photo pickers), so taking a photo or
 * picking a file needs no permission. Errors carry a code that mobix/phone.py knows.
 */
class Phone(private val activity: Activity) : MethodChannel.MethodCallHandler {
    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private var nextCode = 7000
    private val results = HashMap<Int, (Int, Intent?) -> Unit>()
    private val permissions = HashMap<Int, () -> Unit>()

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        try {
            when (call.method) {
                "camera" -> camera(call, result)
                "pick" -> pick(call, result)
                "location" -> location(call, result)
                "notify" -> withPermission(result, notificationPermissions(), "notifications") {
                    result.success(Notifications.show(activity, call.arguments()!!))
                }
                "cancel_notification" -> result.success(Notifications.cancel(activity, call.argument<Int>("id")))
                "push_register" -> {
                    if (!Push.BUILT_IN) result.error("no_push", null, null)
                    else withPermission(result, notificationPermissions(), "notifications") { Push.register(activity, result) }
                }
                "push_id" -> Push.register(activity, result)         // agreed before: nobody is asked again
                "push_unregister" -> {
                    Notifications.listen(activity, false)
                    Push.unregister()
                    result.success(true)
                }
                "background_sync" -> result.success(SyncJob.plan(activity, call.argument<Number>("every")!!.toLong()))
                "app_settings" -> {
                    activity.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.fromParts("package", activity.packageName, null)))
                    result.success(true)
                }
                else -> result.notImplemented()
            }
        } catch (e: Exception) {
            result.error("failed", e.message ?: e.javaClass.simpleName, null)
        }
    }

    // ------------------------------------------------------------ answers of other screens
    private fun open(intent: Intent, done: (Int, Intent?) -> Unit) {
        val code = nextCode++
        results[code] = done
        try {
            @Suppress("DEPRECATION")
            activity.startActivityForResult(intent, code)
        } catch (e: Exception) {
            results.remove(code)
            throw e
        }
    }

    fun onActivityResult(code: Int, resultCode: Int, data: Intent?): Boolean {
        val done = results.remove(code) ?: return false
        done(resultCode, data)
        return true
    }

    fun onPermissions(code: Int): Boolean {
        val done = permissions.remove(code) ?: return false
        done()
        return true
    }

    private fun granted(p: String) = activity.checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED

    private fun declared(p: String): Boolean = try {
        @Suppress("DEPRECATION")
        activity.packageManager.getPackageInfo(activity.packageName, PackageManager.GET_PERMISSIONS)
            .requestedPermissions?.contains(p) == true
    } catch (e: Exception) {
        false
    }

    private fun notificationPermissions(): List<String> =
        if (Build.VERSION.SDK_INT >= 33) listOf(Manifest.permission.POST_NOTIFICATIONS) else emptyList()

    /** Runs [then] with one of [wanted] granted; asks the person when needed. */
    private fun withPermission(result: MethodChannel.Result, wanted: List<String>, name: String, then: () -> Unit) {
        if (wanted.isEmpty() || wanted.any { granted(it) }) return then()
        val ask = wanted.filter { declared(it) }
        if (ask.isEmpty()) return result.error("undeclared", name, null)
        val code = nextCode++
        permissions[code] = {
            if (wanted.any { granted(it) }) {
                try {
                    then()
                } catch (e: Exception) {
                    result.error("failed", e.message ?: e.javaClass.simpleName, null)
                }
            } else {
                // Android no longer asks after two refusals: only the settings can change it.
                val forGood = ask.none { activity.shouldShowRequestPermissionRationale(it) }
                result.error(if (forGood) "denied_forever" else "denied", name, null)
            }
        }
        activity.requestPermissions(ask.toTypedArray(), code)
    }

    // ------------------------------------------------------------ camera
    private fun folder(): File = File(activity.cacheDir, "mobix-files/" + UUID.randomUUID()).apply { mkdirs() }

    private fun camera(call: MethodCall, result: MethodChannel.Result) {
        val video = call.argument<Boolean>("video") == true
        val go = {
            val file = File(folder(), if (video) "video.mp4" else "photo.jpg")
            val uri = FileProvider.getUriForFile(activity, activity.packageName + ".mobix.files", file)
            val intent = Intent(if (video) MediaStore.ACTION_VIDEO_CAPTURE else MediaStore.ACTION_IMAGE_CAPTURE)
                .putExtra(MediaStore.EXTRA_OUTPUT, uri)
                .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION or Intent.FLAG_GRANT_READ_URI_PERMISSION)
            intent.clipData = android.content.ClipData.newRawUri("", uri)
            if (video) call.argument<Int>("max_seconds")?.let { intent.putExtra(MediaStore.EXTRA_DURATION_LIMIT, it) }
            try {
                open(intent) { code, _ ->
                    if (code != Activity.RESULT_OK || file.length() == 0L) {
                        file.parentFile?.deleteRecursively()
                        result.success(emptyList<Any>())
                    } else work(result) {
                        if (!video) shrink(file, call.argument<Int>("max_size") ?: 0)
                        listOf(describe(file, if (video) "video/mp4" else "image/jpeg"))
                    }
                }
            } catch (e: android.content.ActivityNotFoundException) {
                result.error("no_camera", "This phone has no camera app", null)
            }
        }
        // Not needed for the camera app, unless the app itself lists the permission: then Android wants it granted.
        if (declared(Manifest.permission.CAMERA)) withPermission(result, listOf(Manifest.permission.CAMERA), "camera", go) else go()
    }

    private fun describe(f: File, mime: String?) =
        mapOf("path" to f.path, "name" to f.name, "mime" to mime, "size" to f.length())

    private fun work(result: MethodChannel.Result, job: () -> Any?) = worker.execute {
        try {
            val value = job()
            main.post { result.success(value) }
        } catch (e: Throwable) {     // OutOfMemoryError too
            main.post { result.error("failed", e.message ?: e.javaClass.simpleName, null) }
        }
    }

    /** Turns the picture upright and makes its longer side at most [max] pixels. Its GPS position goes away with that. */
    private fun shrink(file: File, max: Int) {
        if (max <= 0) return
        val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.path, size)
        if (size.outWidth <= 0 || size.outMimeType == "image/gif") return
        val turn = try {
            when (ExifInterface(file.path).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1)) {
                ExifInterface.ORIENTATION_ROTATE_90 -> 90f
                ExifInterface.ORIENTATION_ROTATE_180 -> 180f
                ExifInterface.ORIENTATION_ROTATE_270 -> 270f
                else -> 0f
            }
        } catch (e: Exception) {
            0f
        }
        val longer = maxOf(size.outWidth, size.outHeight)
        var sample = 1
        while (longer / (sample * 2) >= max) sample *= 2
        val read = BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample }) ?: return
        val scale = minOf(1f, max.toFloat() / maxOf(read.width, read.height))
        val how = Matrix().apply { postScale(scale, scale); postRotate(turn) }
        val ready = Bitmap.createBitmap(read, 0, 0, read.width, read.height, how, true)
        val png = size.outMimeType == "image/png"
        file.outputStream().use { ready.compress(if (png) Bitmap.CompressFormat.PNG else Bitmap.CompressFormat.JPEG, 88, it) }
    }

    // ------------------------------------------------------------ files
    private fun pick(call: MethodCall, result: MethodChannel.Result) {
        val types = call.argument<List<String>>("types") ?: emptyList()
        val many = call.argument<Boolean>("multiple") == true
        val media = types.isNotEmpty() && types.all { it.startsWith("image/") || it.startsWith("video/") }
        val intent: Intent
        if (media && Build.VERSION.SDK_INT >= 33) {       // Android's photo picker: shows photos, asks no permission
            intent = Intent(MediaStore.ACTION_PICK_IMAGES)
            if (types.size == 1) intent.type = types[0]
            if (many) intent.putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, minOf(50, MediaStore.getPickImagesMaxLimit()))
        } else {
            intent = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            intent.type = if (types.size == 1) types[0] else "*/*"
            if (types.size > 1) intent.putExtra(Intent.EXTRA_MIME_TYPES, types.toTypedArray())
            intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, many)
        }
        open(intent) { code, data ->
            val uris = ArrayList<Uri>()
            if (code == Activity.RESULT_OK && data != null) {
                val clip = data.clipData
                if (clip != null) for (i in 0 until clip.itemCount) clip.getItemAt(i).uri?.let { uris.add(it) }
                else data.data?.let { uris.add(it) }
            }
            work(result) { uris.map { copy(it, call.argument<Int>("max_size") ?: 0) } }
        }
    }

    /** The picked file, copied into the app's cache: Python then has a normal path. */
    private fun copy(uri: Uri, maxSize: Int): Map<String, Any?> {
        val resolver = activity.contentResolver
        val mime = resolver.getType(uri)
        var name: String? = null
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
            if (it.moveToFirst()) name = it.getString(0)
        }
        // The name comes from another app: only its last part, and nothing that means a folder.
        var safe = (name ?: "file").substringAfterLast('/').substringAfterLast('\\').replace("\u0000", "").trim()
        if (safe.isEmpty() || safe == "." || safe == "..") safe = "file"
        if (safe.toByteArray().size > 180) {
            val ext = safe.substringAfterLast('.', "").take(10)
            safe = safe.take(40) + if (ext.isEmpty()) "" else ".$ext"
        }
        if (!safe.contains('.')) MimeTypeMap.getSingleton().getExtensionFromMimeType(mime)?.let { safe += ".$it" }
        val file = File(folder(), safe)
        (resolver.openInputStream(uri) ?: throw java.io.IOException("The file can't be opened")).use { from ->
            file.outputStream().use { from.copyTo(it) }
        }
        if (mime?.startsWith("image/") == true) shrink(file, maxSize)
        return describe(file, mime)
    }

    // ------------------------------------------------------------ location
    private fun location(call: MethodCall, result: MethodChannel.Result) {
        val fine = Manifest.permission.ACCESS_FINE_LOCATION
        val coarse = Manifest.permission.ACCESS_COARSE_LOCATION
        val precise = call.argument<Boolean>("precise") != false
        withPermission(result, if (precise) listOf(fine, coarse) else listOf(coarse, fine), "location") {
            find(call.argument<Int>("timeout") ?: 20000, precise && granted(fine), result)
        }
    }

    @android.annotation.SuppressLint("MissingPermission")
    private fun find(timeout: Int, precise: Boolean, result: MethodChannel.Result) {
        val lm = activity.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val names = ArrayList<String>()
        if (Build.VERSION.SDK_INT >= 31) names.add(LocationManager.FUSED_PROVIDER)
        names.add(LocationManager.NETWORK_PROVIDER)
        if (granted(Manifest.permission.ACCESS_FINE_LOCATION)) names.add(LocationManager.GPS_PROVIDER)
        val usable = names.filter { lm.allProviders.contains(it) && lm.isProviderEnabled(it) }
        if (usable.isEmpty()) return result.error("off", "Location is switched off", null)
        var best: Location? = usable.mapNotNull { lm.getLastKnownLocation(it) }.maxByOrNull { it.time }
        val wanted = if (precise) 40f else 2000f
        fun good(l: Location?) = l != null && l.accuracy <= wanted && System.currentTimeMillis() - l.time < 60_000
        fun answer(l: Location) = result.success(mapOf("latitude" to l.latitude, "longitude" to l.longitude,
            "accuracy" to l.accuracy.toDouble(), "altitude" to (if (l.hasAltitude()) l.altitude else null), "time" to l.time))
        if (good(best)) return answer(best!!)
        var done = false
        lateinit var listener: LocationListener
        fun finish() {
            if (done) return
            done = true
            lm.removeUpdates(listener)
            val l = best
            if (l != null && System.currentTimeMillis() - l.time < 10 * 60_000) answer(l)
            else result.error("timeout", "No position was found", null)
        }
        val started = System.currentTimeMillis()
        listener = object : LocationListener {
            override fun onLocationChanged(location: Location) {
                val b = best
                if (b == null || b.time < started || location.accuracy <= b.accuracy) best = location
                if (good(best)) finish()
                else main.postDelayed({ finish() }, 6000)       // a rough one is there: a little time for a better one
            }

            // Android 10 and older call these on every listener and crash without them.
            @Deprecated("Deprecated in Java")
            override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}
            override fun onProviderEnabled(provider: String) {}
            override fun onProviderDisabled(provider: String) {}
        }
        for (p in usable) lm.requestLocationUpdates(p, 0L, 0f, listener, Looper.getMainLooper())
        main.postDelayed({ finish() }, timeout.toLong())
    }
}
