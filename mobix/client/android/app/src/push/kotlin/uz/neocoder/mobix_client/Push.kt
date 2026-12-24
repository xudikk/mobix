package uz.neocoder.mobix_client

import android.content.Context
import android.util.Log
import com.google.firebase.installations.FirebaseInstallations
import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import io.flutter.plugin.common.MethodChannel

/** An app with PUSH_URL (Gradle's mobixPush=true). src/nopush/ has the one for all others. */
object Push {
    const val BUILT_IN = true
    private var turn = 0          // an answer from before unregister() must not switch messages on again

    /** Registers this phone with Firebase and answers with its address, the installation id. */
    fun register(context: Context, result: MethodChannel.Result) {
        val app = context.applicationContext
        val mine = ++turn
        FirebaseMessaging.getInstance().register()
            .continueWithTask { done ->
                done.exception?.let { throw it }
                FirebaseInstallations.getInstance().id
            }
            .addOnCompleteListener { done ->
                if (mine != turn) {
                    if (done.isSuccessful && !Notifications.listens(app)) FirebaseMessaging.getInstance().unregister()
                    result.error("failed", "Taken back meanwhile", null)
                } else if (done.isSuccessful) {
                    Notifications.listen(app, true)
                    result.success(done.result)
                } else {
                    result.error("failed", done.exception?.message ?: "Firebase did not answer", null)
                }
            }
    }

    /** Firebase forgets the phone too. Without internet it does not; nothing is shown all the same. */
    fun unregister() {
        turn++
        FirebaseMessaging.getInstance().unregister()
            .addOnFailureListener { Log.w("mobix", "push: $it") }
    }
}

class PushService : FirebaseMessagingService() {
    override fun onMessageReceived(message: RemoteMessage) = Notifications.push(applicationContext, message.data)
}
