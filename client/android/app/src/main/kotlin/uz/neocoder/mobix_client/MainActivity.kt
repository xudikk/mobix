package uz.neocoder.mobix_client

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "mobix/python").setMethodCallHandler { call, result ->
            when (call.method) {
                // The address of the app's Python: started here when the APK carries it.
                "server" -> result.success(if (PythonRunner.bundled(this)) PythonRunner.start(this) else null)
                else -> result.notImplemented()
            }
        }
    }
}
