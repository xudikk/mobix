package uz.neocoder.mobix_client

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

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "mobix/python").setMethodCallHandler { call, result ->
            when (call.method) {
                // The address of the app's Python: started here when the APK carries it.
                "server" -> result.success(if (PythonRunner.bundled(this)) PythonRunner.start(this) else null)
                // Mobix Preview (no Python inside): remember the computer's address between launches.
                "lastAddress" -> result.success(getSharedPreferences("mobix", MODE_PRIVATE).getString("address", null))
                // Opened from a mobix://IP:PORT/CODE link (the QR code of `mobix runserver --phone`).
                "linkAddress" -> result.success(intent?.data?.let { u ->
                    if (u.scheme == "mobix" && u.host != null) {
                        val code = u.path?.trim('/')?.takeIf { it.isNotEmpty() }
                        "${u.host}:${if (u.port > 0) u.port else 8550}" + (code?.let { "/$it" } ?: "")
                    } else null
                })
                "saveAddress" -> {
                    getSharedPreferences("mobix", MODE_PRIVATE).edit().putString("address", call.arguments as String?).apply()
                    result.success(null)
                }
                else -> result.notImplemented()
            }
        }
    }
}
