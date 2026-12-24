package uz.neocoder.mobix_client

import android.content.Context
import io.flutter.plugin.common.MethodChannel

/** An app without PUSH_URL: nothing of Firebase is in it. src/push/ has the other one. */
object Push {
    const val BUILT_IN = false

    @Suppress("UNUSED_PARAMETER")
    fun register(context: Context, result: MethodChannel.Result) = result.error("no_push", null, null)

    fun unregister() {}
}
