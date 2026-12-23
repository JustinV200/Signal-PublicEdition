// What ConsoleActivity asks of the rest of the phone: open the Tailscale app, and this app's
// own version (for the WebView's user-agent mark).
package io.github.justinv200.glasses.ui

import android.app.Activity
import android.content.Context
import android.widget.Toast
import io.github.justinv200.glasses.R

private const val TAILSCALE_PACKAGE = "com.tailscale.ipn"
private const val UNKNOWN_VERSION = "0"

/** Open the Tailscale app, or say it isn't installed. */
fun openTailscale(activity: Activity) {
    // Visible to this app through the manifest's <queries> entry (Android 11+).
    val launch = activity.packageManager.getLaunchIntentForPackage(TAILSCALE_PACKAGE)
    if (launch == null) {
        Toast.makeText(activity, R.string.console_no_tailscale, Toast.LENGTH_LONG).show()
    } else {
        activity.startActivity(launch)
    }
}

/** This app's versionName, or "0" when it has none. */
@Suppress("DEPRECATION") // getPackageInfo(String, Int) is fine on every version we support
fun appVersion(context: Context): String =
    context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: UNKNOWN_VERSION
