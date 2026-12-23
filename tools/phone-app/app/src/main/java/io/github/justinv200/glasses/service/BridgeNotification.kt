// The foreground service's notification: the connection and hub status in words, a tap
// to open the bridge screen, and a Stop button. Android requires it for a microphone service.
package io.github.justinv200.glasses.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Build
import io.github.justinv200.glasses.R

/** The service notification's id. */
const val NOTIFICATION_ID = 1
private const val CHANNEL_ID = "bridge"
private const val OPEN_REQUEST = 0
private const val STOP_REQUEST = 1
// ui/BridgeActivity, named rather than imported: service sits below ui.
private const val BRIDGE_ACTIVITY = "io.github.justinv200.glasses.ui.BridgeActivity"

/** Builds and updates the bridge notification. */
class BridgeNotification(private val context: Context) {
    private val manager = context.getSystemService(NotificationManager::class.java)

    init {
        // Low importance: always visible in the shade, never buzzes on every status change.
        val channel = NotificationChannel(
            CHANNEL_ID, context.getString(R.string.channel_name), NotificationManager.IMPORTANCE_LOW,
        )
        manager.createNotificationChannel(channel)
    }

    /** The notification for [snapshot]. */
    fun build(snapshot: BridgeSnapshot): Notification {
        val hubText = "Hub: ${snapshot.hubLabel} ${snapshot.hubDetail}".trim()
        val builder = Notification.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_mic)
            .setContentTitle(snapshot.connection)
            .setContentText(hubText)
            .setStyle(Notification.BigTextStyle().bigText("${snapshot.connection}\n$hubText"))
            .setCategory(Notification.CATEGORY_SERVICE)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .addAction(stopAction())
        builder.setContentIntent(openAppIntent())
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            // Otherwise Android 12+ may hold a new service notification back for 10 s.
            builder.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
        }
        return builder.build()
    }

    /** Replace the shown notification with one for [snapshot]. */
    fun show(snapshot: BridgeSnapshot) = manager.notify(NOTIFICATION_ID, build(snapshot))

    // The bridge screen by class name, so service doesn't import ui (ui depends on service).
    private fun openAppIntent(): PendingIntent {
        val open = Intent().setClassName(context, BRIDGE_ACTIVITY)
        return PendingIntent.getActivity(context, OPEN_REQUEST, open, PendingIntent.FLAG_IMMUTABLE)
    }

    private fun stopAction(): Notification.Action {
        val intent = PendingIntent.getService(
            context, STOP_REQUEST, BridgeService.stopIntent(context), PendingIntent.FLAG_IMMUTABLE,
        )
        val icon = Icon.createWithResource(context, R.drawable.ic_mic)
        return Notification.Action.Builder(icon, context.getString(R.string.notification_stop), intent)
            .build()
    }
}
