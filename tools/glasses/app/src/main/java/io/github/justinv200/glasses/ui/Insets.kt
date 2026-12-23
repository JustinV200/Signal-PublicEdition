// Keeps a screen clear of the system bars and the soft keyboard. targetSdk 35 draws apps
// edge to edge on Android 15, where adjustResize alone no longer shrinks the window, so on
// Android 11+ the app pads the root by the bar, cutout and keyboard insets itself.
package io.github.justinv200.glasses.ui

import android.app.Activity
import android.os.Build
import android.view.View
import android.view.WindowInsets

/**
 * Pad [root] so nothing sits under the status bar, navigation bar, cutout or keyboard.
 *
 * @param activity The activity whose window it is.
 * @param root Its content's root view.
 */
fun padForBarsAndKeyboard(activity: Activity, root: View) {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
        // Android 10 isn't edge to edge: adjustResize shrinks the window for the keyboard,
        // and fitsSystemWindows pads for the bars.
        root.fitsSystemWindows = true
        return
    }
    // The same edge-to-edge layout on 11-14 as 15 enforces, so one rule covers every version.
    activity.window.setDecorFitsSystemWindows(false)
    val types = WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime()
    root.setOnApplyWindowInsetsListener { view, insets ->
        val padding = insets.getInsets(types)
        view.setPadding(padding.left, padding.top, padding.right, padding.bottom)
        WindowInsets.CONSUMED
    }
}
