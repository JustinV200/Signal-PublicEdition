// Keeps the one paired console (its address, the device token and the label the PC gave it)
// in app-private SharedPreferences. The page never sees the token: only native code reads it.
// shortcut: plain private prefs, not Keystore-encrypted (there's no app lock);
// move it into Keystore with the phase 5 screen-lock gate if that is ever wanted.
package io.github.justinv200.glasses.console

import android.content.Context

// res/xml/data_extraction_rules.xml excludes this file (console.xml) by name; rename both together.
private const val PREFS_NAME = "console"
private const val KEY_HOST = "host"
private const val KEY_PORT = "port"
private const val KEY_TOKEN = "device_token"
private const val KEY_LABEL = "label"
private const val NO_PORT = -1

/**
 * A paired console.
 *
 * @property address The phone door it was paired on.
 * @property deviceToken The long-lived device token (`X-Console-Device`). Treat like a password.
 * @property label The PC's name for this phone ("phone").
 */
data class PairedConsole(val address: ConsoleAddress, val deviceToken: String, val label: String)

/** Reads, writes and forgets the [PairedConsole]. */
class ConsoleStore(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    /** The paired console, or null if this phone isn't paired. */
    fun load(): PairedConsole? {
        val host = prefs.getString(KEY_HOST, null) ?: return null
        val token = prefs.getString(KEY_TOKEN, null) ?: return null
        val port = prefs.getInt(KEY_PORT, NO_PORT)
        if (port == NO_PORT) return null
        return PairedConsole(ConsoleAddress(host, port), token, prefs.getString(KEY_LABEL, null).orEmpty())
    }

    /** Replace the paired console. */
    fun save(paired: PairedConsole) {
        prefs.edit()
            .putString(KEY_HOST, paired.address.host)
            .putInt(KEY_PORT, paired.address.port)
            .putString(KEY_TOKEN, paired.deviceToken)
            .putString(KEY_LABEL, paired.label)
            .apply()
    }

    /** Forget the pairing (the PC refused the token: revoked, or 30 days unused). */
    fun clear() {
        prefs.edit().clear().apply()
    }
}
