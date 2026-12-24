package uz.neocoder.mobix_client

import android.content.Intent
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        // Start the app's Python now, while Flutter's engine starts, instead of waiting for Dart to ask.
        if (PythonRunner.bundled(this)) PythonRunner.start(applicationContext)
        super.onCreate(savedInstanceState)
    }

    private var channel: MethodChannel? = null
    private val phone by lazy { Phone(this) }
    private var videos: Videos? = null

    /** IP:PORT/CODE of a mobix:// link (the QR code of `mobix runserver --phone`, or `--usb`). */
    private fun address(intent: Intent?): String? = intent?.data?.let { u ->
        if (u.scheme == "mobix" && u.host != null) {
            val code = u.path?.trim('/')?.takeIf { it.isNotEmpty() }
            "${u.host}:${if (u.port > 0) u.port else 8550}" + (code?.let { "/$it" } ?: "")
        } else null
    }

    // A QR code scanned while Mobix Preview is already open.
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        address(intent)?.let { channel?.invokeMethod("link", it) }
        Notifications.route(this, intent)?.let { channel?.invokeMethod("route", it) }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        if (!phone.onActivityResult(requestCode, resultCode, data)) super.onActivityResult(requestCode, resultCode, data)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        if (!phone.onPermissions(requestCode)) super.onRequestPermissionsResult(requestCode, permissions, grantResults)
    }

    override fun onPause() {
        videos?.pauseAll()
        super.onPause()
    }

    override fun onStop() {
        super.onStop()
        SyncJob.sendSoon(applicationContext)
    }

    override fun cleanUpFlutterEngine(flutterEngine: FlutterEngine) {
        videos?.closeAll()
        super.cleanUpFlutterEngine(flutterEngine)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val messenger = flutterEngine.dartExecutor.binaryMessenger
        MethodChannel(messenger, "mobix/phone").setMethodCallHandler(phone)
        flutterEngine.platformViewsController.registry.registerViewFactory("mobix/webview", WebPageFactory(messenger))
        val video = MethodChannel(messenger, "mobix/video")
        videos = Videos(this, flutterEngine.renderer, video).also { video.setMethodCallHandler(it) }
        channel = MethodChannel(messenger, "mobix/python")
        channel?.setMethodCallHandler { call, result ->
            when (call.method) {
                // The address of the app's Python: started here when the APK carries it.
                "server" -> result.success(if (PythonRunner.bundled(this)) PythonRunner.start(this) else null)
                // Mobix Preview (no Python inside): remember the computer's address between launches.
                "lastAddress" -> result.success(getSharedPreferences("mobix", MODE_PRIVATE).getString("address", null))
                "linkAddress" -> result.success(address(intent))
                "openUrl" -> result.success(try {
                    startActivity(Intent(Intent.ACTION_VIEW, android.net.Uri.parse(call.arguments as String)))
                    true
                } catch (e: Exception) {     // no app for this kind of link
                    false
                })
                "share" -> {
                    val send = Intent(Intent.ACTION_SEND).setType("text/plain")
                        .putExtra(Intent.EXTRA_TEXT, call.argument<String>("text"))
                    startActivity(Intent.createChooser(send, call.argument<String>("title")))
                    result.success(true)
                }
                // The screen of the notification that opened the app.
                "launchRoute" -> result.success(Notifications.route(this, intent))
                "device" -> result.success(android.os.Build.MODEL)
                "saveAddress" -> {
                    getSharedPreferences("mobix", MODE_PRIVATE).edit().putString("address", call.arguments as String?).apply()
                    result.success(null)
                }
                else -> result.notImplemented()
            }
        }
    }
}
