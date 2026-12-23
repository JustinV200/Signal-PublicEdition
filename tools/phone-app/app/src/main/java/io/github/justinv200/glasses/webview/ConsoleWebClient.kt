// The console WebView's navigation and error handling, following WebViewRules: only the
// paired origin loads (and runs JavaScript), the bridge link opens the native screen, the
// sign-in link counts as a lost session, other links go to the browser, outside sub-resources
// are refused, and TLS errors always cancel. No JavaScript interface: the page reaches native
// code only through its two links, signal-app://bridge and signal-app://signin.
package io.github.justinv200.glasses.webview

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.net.http.SslError
import android.util.Log
import android.webkit.SslErrorHandler
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import io.github.justinv200.glasses.console.ConsoleReply
import io.github.justinv200.glasses.console.PROBLEM_HEADER
import io.github.justinv200.glasses.console.problemForStatus
import java.io.ByteArrayInputStream

private const val TAG = "ConsoleWebClient"
private const val HTTP_FORBIDDEN = 403

/** What the page needs from the activity. Called on the main thread. */
interface ConsolePageListener {
    /** The page's Voice tab asked for the native bridge screen. */
    fun onOpenBridge()

    /** The page itself couldn't load; [reply] says why (Unreachable, DoorShut, BadCertificate...). */
    fun onPageFailed(reply: ConsoleReply)

    /** An API call answered 401, or the signed-out page asked: the page session ended, so sign in again. */
    fun onSessionLost()

    /** The page finished loading with no main-frame failure (the time to reset retry backoff). */
    fun onPageShown()
}

/**
 * The WebViewClient for the console page.
 *
 * @param listener Where page events go.
 */
class ConsoleWebClient(private val listener: ConsolePageListener) : WebViewClient() {
    /** The paired door's rules; null (nothing allowed) until the first page load. */
    @Volatile
    var rules: WebViewRules? = null
    private val pageLoad = PageLoad()

    /** A new load of the console page begins; called by loadConsolePage. */
    fun beginLoad() = pageLoad.begin()

    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
        val url = request.url.toString()
        when (rules?.navigationFor(url) ?: Navigation.BLOCK) {
            Navigation.LOAD_INSIDE -> return false
            Navigation.OPEN_BRIDGE -> listener.onOpenBridge()
            Navigation.SIGN_IN -> listener.onSessionLost()
            Navigation.OPEN_IN_BROWSER -> openInBrowser(view, request.url)
            Navigation.BLOCK -> Log.w(TAG, "blocked a navigation to a ${request.url.scheme} URL")
        }
        return true
    }

    @SuppressLint("SetJavaScriptEnabled") // true only for the paired origin
    override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
        // Belt and braces: nothing outside the origin should ever start, but if it does,
        // it gets no JavaScript and is stopped at once.
        val isInside = rules?.isInside(url) == true
        view.settings.javaScriptEnabled = isInside
        if (!isInside) view.stopLoading()
    }

    override fun onPageFinished(view: WebView, url: String) {
        if (pageLoad.finish(rules?.isInside(url) == true)) listener.onPageShown()
    }

    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
        // Runs on a WebView thread; rules is volatile and WebViewRules is immutable.
        val current = rules
        if (current != null && !current.blocksRequest(request.url.toString())) return null
        return WebResourceResponse(
            "text/plain", "utf-8", HTTP_FORBIDDEN, "Blocked", emptyMap(), ByteArrayInputStream(ByteArray(0)),
        )
    }

    override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
        if (!request.isForMainFrame) return
        pageLoad.fail()
        listener.onPageFailed(ConsoleReply.Unreachable)
    }

    override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
        val url = request.url.toString()
        val current = rules ?: return
        if (request.isForMainFrame && current.isInside(url)) {
            pageLoad.fail()
            listener.onPageFailed(problemForStatus(response.statusCode, problemHeader(response)))
        } else if (current.isSessionLost(url, response.statusCode)) {
            listener.onSessionLost()
        }
    }

    override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
        // Never proceed past a certificate error.
        handler.cancel()
        pageLoad.fail()
        listener.onPageFailed(ConsoleReply.BadCertificate)
    }

    // Header names may arrive in any case (HTTP/2 lower-cases them).
    private fun problemHeader(response: WebResourceResponse): String? {
        val headers = response.responseHeaders ?: return null
        return headers.entries.firstOrNull { it.key.equals(PROBLEM_HEADER, ignoreCase = true) }?.value
    }

    private fun openInBrowser(view: WebView, uri: Uri) {
        val intent = Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE)
        try {
            view.context.startActivity(intent)
        } catch (error: ActivityNotFoundException) {
            Log.w(TAG, "no app opens ${uri.scheme} links", error)
        }
    }
}
