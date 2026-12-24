package uz.neocoder.mobix_client

import android.Manifest
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.util.Log
import java.io.IOException
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.ConcurrentHashMap

/**
 * SYNC_BACKGROUND: mobix.sync while the app is closed.
 *
 * Android's own JobScheduler decides when: only with a connection, together with other apps' work, less often for
 * apps that are rarely opened, and not while the phone sleeps. No service stays running, nothing is polled.
 * The job starts the app's Python the way opening the app does (or finds it running) and asks it over the same
 * local socket, with the same code: "JOB <code> sync". The answer is "done", "retry" or "off" (sync.background).
 */
class SyncJob : JobService() {
    private class Round {
        @Volatile var stopped = false
        @Volatile var socket: Socket? = null
        fun stop() {
            stopped = true
            try { socket?.close() } catch (_: IOException) {}
        }
    }

    private val rounds = ConcurrentHashMap<Int, Round>()

    override fun onStartJob(params: JobParameters): Boolean {
        val round = Round()
        rounds.put(params.jobId, round)?.stop()
        Thread({
            val answer = try {
                ask(round, if (params.jobId == SEND) "send" else "sync")
            } catch (e: Exception) {
                Log.w("mobix", "sync in the background: $e")
                "retry"
            }
            if (!round.stopped) {
                rounds.remove(params.jobId, round)
                if (answer == "off") plan(applicationContext, 0)
                jobFinished(params, answer == "retry")
            }
        }, "mobix-sync-job").start()
        return true
    }

    /** The connection went away, or the time is up. What was not sent stays noted in the database: try again. */
    override fun onStopJob(params: JobParameters): Boolean {
        rounds.remove(params.jobId)?.stop()
        return true
    }

    private fun ask(round: Round, what: String): String {
        if (!PythonRunner.bundled(this)) return "off"
        val (host, code) = PythonRunner.start(applicationContext).split("/", limit = 2)
        val port = host.substringAfterLast(':').toInt()
        val end = System.currentTimeMillis() + START_MS
        while (true) {
            val s = Socket()
            round.socket = s
            if (round.stopped) return "retry"
            try {
                s.connect(InetSocketAddress("127.0.0.1", port), 2000)
            } catch (e: IOException) {        // Python is still starting
                s.close()
                if (round.stopped || System.currentTimeMillis() > end) throw e
                Thread.sleep(300)
                continue
            }
            return s.use {
                it.soTimeout = ROUND_MS
                it.getOutputStream().write("JOB $code $what\n".toByteArray())
                it.getInputStream().bufferedReader().readLine() ?: "retry"
            }
        }
    }

    companion object {
        private const val SYNC = 7301       // every SYNC_BACKGROUND_EVERY
        private const val SEND = 7302       // once, after the person left the app
        private const val START_MS = 60_000L
        private const val ROUND_MS = 9 * 60_000

        private fun prefs(context: Context) = context.getSharedPreferences("mobix_sync", Context.MODE_PRIVATE)

        private fun scheduler(context: Context) =
            context.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler

        private fun job(context: Context, id: Int): JobInfo.Builder {
            val boot = context.checkSelfPermission(Manifest.permission.RECEIVE_BOOT_COMPLETED)
            return JobInfo.Builder(id, ComponentName(context, SyncJob::class.java))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setBackoffCriteria(30_000, JobInfo.BACKOFF_POLICY_EXPONENTIAL)
                .setPersisted(boot == PackageManager.PERMISSION_GRANTED)
        }

        /** Every [every] ms from now on; 0 takes it back. Mobix Preview has no Python of its own to start. */
        fun plan(context: Context, every: Long): Boolean {
            val on = every > 0 && PythonRunner.bundled(context)
            prefs(context).edit().putBoolean("on", on).apply()
            val jobs = scheduler(context)
            if (!on) {
                jobs.cancel(SYNC)
                jobs.cancel(SEND)
                return false
            }
            val period = maxOf(every, JobInfo.getMinPeriodMillis())
            // Planning it again would start the period anew, each time the app is opened.
            if (jobs.getPendingJob(SYNC)?.intervalMillis == period) return true
            val job = job(context, SYNC).setPeriodic(period)
            if (Build.VERSION.SDK_INT >= 26) job.setRequiresBatteryNotLow(true)
            return jobs.schedule(job.build()) == JobScheduler.RESULT_SUCCESS
        }

        /** The app went out of sight: what was changed without internet is sent as soon as there is some. */
        fun sendSoon(context: Context) {
            if (!prefs(context).getBoolean("on", false)) return
            try {
                scheduler(context).schedule(job(context, SEND).setMinimumLatency(10_000).build())
            } catch (e: Exception) {
                Log.w("mobix", "sync in the background: $e")
            }
        }
    }
}
