// Locks the console WebView's settings down and marks its user agent, so the page knows it
// runs inside the app (console web/src/mobile/voice/appAgent.ts looks for APP_AGENT_MARK).
package io.github.justinv200.glasses.webview

import android.annotation.SuppressLint
import android.webkit.WebSettings
import android.webkit.WebView

/** The console page's in-app marker (appAgent.ts APP_AGENT_MARK); the app version follows it. */
const val APP_AGENT_MARK = "SignalGlassesApp/"

/**
 * Apply the lock-down settings. JavaScript stays off here: [loadConsolePage] turns it on
 * only for the paired origin, and ConsoleWebClient turns it off for anything else.
 *
 * @param webView The console WebView.
 * @param appVersion The app's versionName, added after [APP_AGENT_MARK].
 */
fun lockDown(webView: WebView, appVersion: String) {
    WebView.setWebContentsDebuggingEnabled(false)
    webView.settings.apply {
        javaScriptEnabled = false
        // The page keeps its session token in sessionStorage, as on the desktop.
        domStorageEnabled = true
        allowFileAccess = false
        allowContentAccess = false
        mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        // A target=_blank link then navigates this WebView, where the rules send it to the browser.
        setSupportMultipleWindows(false)
        javaScriptCanOpenWindowsAutomatically = false
        setGeolocationEnabled(false)
        userAgentString = "$userAgentString $APP_AGENT_MARK$appVersion"
    }
}

/**
 * Load the console page at [url] under [rules], with JavaScript on only if it is the paired origin.
 *
 * @param webView The console WebView (already passed through [lockDown]).
 * @param client Its ConsoleWebClient, which gets the rules for this door.
 * @param rules The paired door's rules.
 * @param url The page with its login key (SignInStep.ShowPage).
 */
@SuppressLint("SetJavaScriptEnabled") // the page is the console's own, and only it gets JavaScript
fun loadConsolePage(webView: WebView, client: ConsoleWebClient, rules: WebViewRules, url: String) {
    client.rules = rules
    client.beginLoad()
    val isInside = rules.isInside(url)
    webView.settings.javaScriptEnabled = isInside
    if (isInside) webView.loadUrl(url)
}
