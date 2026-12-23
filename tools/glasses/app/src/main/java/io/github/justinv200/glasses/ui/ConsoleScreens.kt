// The console screen's three views (the page's WebView, the native pairing screen and the
// native "can't reach the PC" screen) and which one shows. Text only: every state is words.
package io.github.justinv200.glasses.ui

import android.app.Activity
import android.view.View
import android.webkit.WebView
import android.widget.EditText
import android.widget.TextView
import io.github.justinv200.glasses.R

/** Which of the console screen's views shows. */
enum class ConsoleScreen {
    /** The console's phone page. */
    PAGE,

    /** Pairing: paste the `#pair=` link. */
    PAIRING,

    /** Connecting, or what's wrong and when the next try is. */
    STATUS,
}

/**
 * The views of `activity_console.xml`.
 *
 * @param activity The ConsoleActivity, already showing that layout.
 */
class ConsoleScreens(private val activity: Activity) {
    /** The console page's WebView. */
    val webView: WebView = activity.findViewById(R.id.console_web)
    private val pairingPanel: View = activity.findViewById(R.id.pairing_panel)
    private val statusPanel: View = activity.findViewById(R.id.status_panel)
    private val pairingState: TextView = activity.findViewById(R.id.pairing_state)
    private val pairingMessage: TextView = activity.findViewById(R.id.pairing_message)
    private val linkInput: EditText = activity.findViewById(R.id.pair_link_input)
    private val statusProblem: TextView = activity.findViewById(R.id.status_problem)
    private val statusRetry: TextView = activity.findViewById(R.id.status_retry)

    /** The screen showing now (the layout starts on STATUS). */
    var current = ConsoleScreen.STATUS
        private set

    /** Show the page. */
    fun showPage() = show(ConsoleScreen.PAGE)

    /**
     * Show the pairing screen.
     *
     * @param state Whether and to what this phone is paired.
     * @param message What just happened ("" for nothing).
     */
    fun showPairing(state: String, message: String) {
        pairingState.text = state
        pairingMessage.text = message
        show(ConsoleScreen.PAIRING)
    }

    /** Replace the pairing screen's message line. */
    fun setPairingMessage(message: String) {
        pairingMessage.text = message
    }

    /**
     * Show the status screen.
     *
     * @param problem What's happening or wrong, in words.
     * @param retry When the next try is ("" for none).
     */
    fun showStatus(problem: String, retry: String) {
        statusProblem.text = problem
        statusRetry.text = retry
        show(ConsoleScreen.STATUS)
    }

    /** The pasted text, and clear the field so a key doesn't sit on screen. */
    fun takeLinkText(): String {
        val text = linkInput.text.toString()
        linkInput.text.clear()
        return text
    }

    /** Run [action] when the button [id] is tapped. */
    fun onClick(id: Int, action: () -> Unit) {
        activity.findViewById<View>(id).setOnClickListener { action() }
    }

    private fun show(screen: ConsoleScreen) {
        current = screen
        webView.visibility = if (screen == ConsoleScreen.PAGE) View.VISIBLE else View.GONE
        pairingPanel.visibility = if (screen == ConsoleScreen.PAIRING) View.VISIBLE else View.GONE
        statusPanel.visibility = if (screen == ConsoleScreen.STATUS) View.VISIBLE else View.GONE
    }
}
