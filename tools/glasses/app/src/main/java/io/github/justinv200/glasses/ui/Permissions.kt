// Runtime permission and battery-optimisation helpers for BridgeActivity.
// RECORD_AUDIO is required; POST_NOTIFICATIONS (13+) is asked for but optional, since the
// service still runs without its notification showing.
package io.github.justinv200.glasses.ui

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings

/** Request code for the permission prompt. */
const val PERMISSION_REQUEST = 1

/** Whether the app may record audio. */
fun hasMicPermission(context: Context): Boolean =
    context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

/** The runtime permissions not granted yet. */
fun missingPermissions(context: Context): Array<String> {
    val wanted = mutableListOf(Manifest.permission.RECORD_AUDIO)
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        wanted += Manifest.permission.POST_NOTIFICATIONS
    }
    return wanted
        .filter { context.checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        .toTypedArray()
}

/** The battery exemption state in words. */
fun batteryStatusText(context: Context): String =
    if (isBatteryExempt(context)) {
        "Battery optimisation: off for this app, so it can run with the screen off."
    } else {
        "Battery optimisation: on. Android may stop the bridge with the screen off; tap below."
    }

/**
 * Ask Android to exempt the app from battery optimisation (or open the list if it already is).
 * The direct request is fine for a sideloaded app; Play policy would restrict it.
 */
@SuppressLint("BatteryLife")
fun requestBatteryExemption(activity: Activity) {
    val intent = if (isBatteryExempt(activity)) {
        Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
    } else {
        Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${activity.packageName}"))
    }
    activity.startActivity(intent)
}

private fun isBatteryExempt(context: Context): Boolean =
    context.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(context.packageName)
