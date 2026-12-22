package uz.neocoder.mobix_client

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.view.View
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.MethodChannel
import io.flutter.plugin.common.StandardMessageCodec
import io.flutter.plugin.platform.PlatformView
import io.flutter.plugin.platform.PlatformViewFactory

class WebPageFactory(private val messenger: BinaryMessenger) : PlatformViewFactory(StandardMessageCodec.INSTANCE) {
    @Suppress("UNCHECKED_CAST")
    override fun create(context: Context, viewId: Int, args: Any?): PlatformView =
        WebPage(context, messenger, viewId, args as? Map<String, Any?> ?: emptyMap())
}

/**
 * A web page inside a screen (ui.WebView). The page gets nothing of the app: no files, no bridge to Python,
 * no plain http, and with allowed_hosts it can't leave those sites.
 */
@SuppressLint("SetJavaScriptEnabled")
class WebPage(private val context: Context, messenger: BinaryMessenger, id: Int, args: Map<String, Any?>) : PlatformView {
    private val channel = MethodChannel(messenger, "mobix/webview/$id")
    private val hosts = (args["allowed_hosts"] as? List<*>)?.map { it.toString().lowercase() }
    private val web = WebView(context)

    init {
        web.settings.apply {
            javaScriptEnabled = args["javascript"] != false
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            mediaPlaybackRequiresUserGesture = true
            setSupportMultipleWindows(false)
            setGeolocationEnabled(false)
            builtInZoomControls = true
            displayZoomControls = false
        }
        (args["user_agent"] as? String)?.let { web.settings.userAgentString = it }
        web.setBackgroundColor(android.graphics.Color.TRANSPARENT)
        web.webChromeClient = WebChromeClient()
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean = !mayOpen(request.url, request.isForMainFrame)

            override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) = tell("url_change", url)

            override fun onPageFinished(view: WebView, url: String) = tell("load", url)

            override fun doUpdateVisitedHistory(view: WebView, url: String, isReload: Boolean) = tell("url_change", url)

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) tell("error", error.description.toString())
            }
        }
        channel.setMethodCallHandler { call, result ->
            when (call.method) {
                "load" -> load(call.argument("url"), call.argument("html"))
                "reload" -> web.reload()
                "back" -> if (web.canGoBack()) web.goBack()
                else -> return@setMethodCallHandler result.notImplemented()
            }
            result.success(null)
        }
        load(args["url"] as? String, args["html"] as? String)
    }

    private fun tell(event: String, value: String) = channel.invokeMethod(event, value)

    private fun allowed(uri: Uri): Boolean {
        val host = uri.host?.lowercase() ?: return hosts == null
        return hosts == null || hosts.any { host == it || host.endsWith(".$it") }
    }

    /** https stays here; mail, phone and map links go to their apps; everything else is refused. */
    private fun mayOpen(uri: Uri, mainFrame: Boolean): Boolean {
        val scheme = uri.scheme?.lowercase()
        if (scheme == "https" || scheme == "about" || scheme == "blob") {
            if (!mainFrame || scheme != "https" || allowed(uri)) return true
            tell("blocked", uri.toString())
            return false
        }
        if (mainFrame && scheme in listOf("mailto", "tel", "sms", "geo")) {
            try {
                context.startActivity(Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } catch (e: Exception) {     // no app for it
            }
            return false
        }
        tell("blocked", uri.toString())
        return false
    }

    private fun load(url: String?, html: String?) {
        if (html != null) return web.loadDataWithBaseURL(null, html, "text/html", "utf-8", null)
        val uri = Uri.parse(url ?: return)
        if (uri.scheme?.lowercase() == "https" && allowed(uri)) web.loadUrl(uri.toString())
        else tell("error", "Only https pages" + (if (hosts != null) " of " + hosts.joinToString() else "") + " open here")
    }

    override fun getView(): View = web

    override fun dispose() {
        channel.setMethodCallHandler(null)
        web.stopLoading()
        web.destroy()
    }
}
