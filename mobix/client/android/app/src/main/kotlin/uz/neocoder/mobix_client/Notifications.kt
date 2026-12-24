package uz.neocoder.mobix_client

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import org.json.JSONObject
import java.util.Calendar
import java.util.UUID

/** Notifications made on the phone itself, now or at a time, with no server and no Google account. */
object Notifications {
    private const val CHANNEL = "mobix"
    const val ROUTE = "mobix_route"
    const val KEY = "mobix_key"
    private const val ID = "mobix_id"

    private fun store(context: Context) = context.getSharedPreferences("mobix_notifications", Context.MODE_PRIVATE)

    /**
     * Any app may start this one with extras of its own. Only a tap on our notification carries this key,
     * so only that opens a screen.
     */
    fun key(context: Context): String {
        val prefs = store(context)
        prefs.getString("key", null)?.let { return it }
        return UUID.randomUUID().toString().also { prefs.edit().putString("key", it).apply() }
    }

    fun route(context: Context, intent: Intent?): String? {
        val route = intent?.getStringExtra(ROUTE) ?: return null
        if (intent.getStringExtra(KEY) != key(context)) return null
        intent.removeExtra(ROUTE)       // once: turning the phone must not open it again
        return route
    }

    /** {id, title, text, at (ms) or null, every ("day", "week", "hour") or null, route, channel} */
    fun show(context: Context, args: Map<String, Any?>): Int {
        val item = JSONObject()
        for (k in listOf("id", "title", "text", "every", "route", "channel")) args[k]?.let { item.put(k, it) }
        val at = (args["at"] as? Number)?.toLong()
        if (at == null) {
            post(context, item)
        } else {
            item.put("at", at)
            save(context, item)
            alarm(context, item)
        }
        return item.getInt("id")
    }

    /** Whether messages of the server are shown: from push.register() until push.unregister(). */
    fun listen(context: Context, on: Boolean) = store(context).edit().putBoolean("push", on).apply()

    fun listens(context: Context) = store(context).getBoolean("push", false)

    /** A message of the server (mobix.contrib.push). One that comes twice, after a lost answer, is shown once. */
    @Synchronized
    fun push(context: Context, data: Map<String, String>) {
        val message = data["mobix_id"] ?: return
        val prefs = store(context)
        if (!prefs.getBoolean("push", false)) return
        val seen = (prefs.getString("seen", null) ?: "").split(' ').filter { it.isNotEmpty() }
        if (message in seen) return
        prefs.edit().putString("seen", (seen + message).takeLast(50).joinToString(" ")).apply()
        show(context, mapOf("id" to ((data["key"] ?: message).hashCode() and 0x7fffffff), "title" to data["title"],
            "text" to data["text"], "route" to data["route"]?.takeIf { it.startsWith("/") }, "channel" to data["channel"]))
    }

    private fun save(context: Context, item: JSONObject) =
        store(context).edit().putString("n" + item.getInt("id"), item.toString()).apply()

    private fun saved(context: Context): List<JSONObject> =
        store(context).all.filterKeys { Regex("n\\d+").matches(it) }.values.mapNotNull {
            try { JSONObject(it as String) } catch (e: Exception) { null }
        }

    private fun pending(context: Context, id: Int): PendingIntent = PendingIntent.getBroadcast(
        context, id, Intent(context, NotificationReceiver::class.java).putExtra(ID, id),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    /** To the minute when the phone is awake; Android may hold it back a few minutes while it sleeps. */
    private fun alarm(context: Context, item: JSONObject) {
        val am = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, item.getLong("at"), pending(context, item.getInt("id")))
    }

    fun cancel(context: Context, id: Int?): Boolean {
        val am = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val ids = if (id != null) listOf(id) else saved(context).map { it.getInt("id") }
        val edit = store(context).edit()
        for (i in ids) {
            am.cancel(pending(context, i))
            edit.remove("n$i")
        }
        edit.apply()
        if (id != null) nm.cancel(id) else nm.cancelAll()
        return true
    }

    /** The time has come. */
    fun fire(context: Context, id: Int) {
        val item = saved(context).firstOrNull { it.getInt("id") == id } ?: return
        post(context, item)
        val next = next(item.getLong("at"), item.optString("every"))
        if (next == null) {
            store(context).edit().remove("n$id").apply()
        } else {
            item.put("at", next)
            save(context, item)
            alarm(context, item)
        }
    }

    /** The next time after now, at the same time of day (also over a change to summer time). */
    private fun next(at: Long, every: String): Long? {
        val field = when (every) {
            "hour" -> Calendar.HOUR_OF_DAY
            "day" -> Calendar.DAY_OF_YEAR
            "week" -> Calendar.WEEK_OF_YEAR
            else -> return null
        }
        val c = Calendar.getInstance().apply { timeInMillis = at }
        val now = System.currentTimeMillis()
        while (c.timeInMillis <= now) c.add(field, 1)
        return c.timeInMillis
    }

    /** Alarms are gone after a restart of the phone and after an update of the app: set them again. */
    fun restore(context: Context) {
        for (item in saved(context)) {
            if (item.getLong("at") <= System.currentTimeMillis()) fire(context, item.getInt("id"))   // missed while off
            else alarm(context, item)
        }
    }

    private fun post(context: Context, item: JSONObject) {
        val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val app = context.applicationInfo.loadLabel(context.packageManager).toString()
        val name = item.optString("channel").ifEmpty { app }
        val channel = if (item.optString("channel").isEmpty()) CHANNEL else "$CHANNEL.$name"
        val b = if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(NotificationChannel(channel, name, NotificationManager.IMPORTANCE_HIGH))
            Notification.Builder(context, channel)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(context).setPriority(Notification.PRIORITY_HIGH).setDefaults(Notification.DEFAULT_ALL)
        }
        val id = item.getInt("id")
        val open = Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP)
        if (item.optString("route").isNotEmpty()) open.putExtra(ROUTE, item.getString("route")).putExtra(KEY, key(context))
        val text = item.optString("text")
        b.setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(item.optString("title"))
            .setContentText(text)
            .setStyle(Notification.BigTextStyle().bigText(text))
            .setAutoCancel(true)
            .setContentIntent(PendingIntent.getActivity(context, id, open,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
        nm.notify(id, b.build())
    }

    fun idOf(intent: Intent): Int? = if (intent.hasExtra(ID)) intent.getIntExtra(ID, 0) else null
}

class NotificationReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED -> Notifications.restore(context)
            else -> Notifications.idOf(intent)?.let { Notifications.fire(context, it) }
        }
    }
}
