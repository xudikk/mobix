package uz.neocoder.mobix_client

import android.app.Activity
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import android.net.Uri
import android.view.WindowManager
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import io.flutter.view.TextureRegistry

/** Video for ui.Video: Android's own player drawing into a Flutter texture (mp4, webm, HLS; adds nothing to the APK). */
class Videos(private val activity: Activity, private val textures: TextureRegistry, private val channel: MethodChannel) :
    MethodChannel.MethodCallHandler {
    private val players = HashMap<Long, Player>()

    private inner class Player(val texture: TextureRegistry.SurfaceProducer, args: Map<String, Any?>) {
        val id = texture.id()
        val media = MediaPlayer()
        var ready = false
        var wantPlay = args["autoplay"] == true
        var width = 0
        var height = 0

        init {
            media.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_MOVIE).build())
            media.isLooping = args["loop"] == true
            val volume = if (args["muted"] == true) 0f else 1f
            media.setVolume(volume, volume)
            media.setOnVideoSizeChangedListener { _, w, h ->
                if (w > 0 && h > 0) {
                    width = w
                    height = h
                    texture.setSize(w, h)
                    media.setSurface(texture.surface)
                    if (ready) tell("size", mapOf("width" to w, "height" to h))
                }
            }
            media.setOnPreparedListener {
                ready = true
                tell("ready", mapOf("duration" to maxOf(0, media.duration), "width" to width, "height" to height))
                if (wantPlay) play()
            }
            media.setOnInfoListener { _, what, _ ->
                if (what == MediaPlayer.MEDIA_INFO_BUFFERING_START) tell("buffering", true)
                if (what == MediaPlayer.MEDIA_INFO_BUFFERING_END || what == MediaPlayer.MEDIA_INFO_VIDEO_RENDERING_START) tell("buffering", false)
                false
            }
            media.setOnCompletionListener {
                wantPlay = false
                awake()
                tell("end", null)
            }
            media.setOnErrorListener { _, what, extra ->
                ready = false
                wantPlay = false
                awake()
                tell("error", if (extra == MediaPlayer.MEDIA_ERROR_UNSUPPORTED) "This phone can't play this kind of video"
                    else "The video can't be played ($what, $extra)")
                true
            }
            texture.setCallback(object : TextureRegistry.SurfaceProducer.Callback {
                // Android may take the surface away while the app is in the background.
                override fun onSurfaceAvailable() {
                    try { media.setSurface(texture.surface) } catch (e: IllegalStateException) { }
                }

                override fun onSurfaceCleanup() {
                    try { media.setSurface(null) } catch (e: IllegalStateException) { }
                }
            })
            val src = args["src"] as String
            if (src.startsWith("https://")) media.setDataSource(activity, Uri.parse(src)) else media.setDataSource(src)
            media.setSurface(texture.surface)
            media.prepareAsync()
        }

        fun tell(event: String, value: Any?) = channel.invokeMethod("event", mapOf("id" to id, "event" to event, "value" to value))

        fun play() {
            wantPlay = true
            if (!ready) return
            @Suppress("DEPRECATION")
            (activity.getSystemService(Context.AUDIO_SERVICE) as AudioManager)
                .requestAudioFocus(null, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN)
            media.start()
            awake()
            tell("playing", true)
        }

        fun pause() {
            wantPlay = false
            if (ready && media.isPlaying) media.pause()
            awake()
            tell("playing", false)
        }

        fun close() {
            media.release()
            texture.release()
        }
    }

    /** The screen stays on while a video plays. */
    private fun awake() {
        val on = players.values.any { it.wantPlay }
        val flag = WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
        if (on) activity.window.addFlags(flag) else activity.window.clearFlags(flag)
    }

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        if (call.method == "create") {
            val texture = textures.createSurfaceProducer()
            try {
                val p = Player(texture, call.arguments()!!)
                players[p.id] = p
                result.success(p.id)
            } catch (e: Exception) {
                texture.release()
                result.error("failed", e.message ?: e.javaClass.simpleName, null)
            }
            return
        }
        val p = players[(call.argument<Number>("id"))?.toLong()] ?: return result.success(null)
        when (call.method) {
            "play" -> p.play()
            "pause" -> p.pause()
            "seek" -> if (p.ready) p.media.seekTo(call.argument<Number>("to")!!.toInt())
            "position" -> return result.success(if (p.ready) p.media.currentPosition else 0)
            "volume" -> call.argument<Number>("to")!!.toFloat().let { p.media.setVolume(it, it) }
            "dispose" -> {
                players.remove(p.id)
                p.close()
                awake()
            }
            else -> return result.notImplemented()
        }
        result.success(null)
    }

    fun pauseAll() = players.values.filter { it.wantPlay }.forEach { it.pause() }

    fun closeAll() {
        players.values.forEach { it.close() }
        players.clear()
    }
}
