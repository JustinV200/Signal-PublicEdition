// Saves the one pairing link in app-private SharedPreferences, so the service can read it.
// shortcut: plain private prefs, not Keystore-encrypted. The token changes every hub run,
// so it is short-lived; upgrade when audiohub gets long-lived device tokens (README, future work).
package io.github.justinv200.glasses.pairing

import android.content.Context

// res/xml/data_extraction_rules.xml excludes this file (pairing.xml) by name; rename both together.
private const val PREFS_NAME = "pairing"
private const val KEY_LINK = "link"

/** Reads and writes the saved [PairingLink]. */
class PairingStore(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    /** The saved link, or null if none is saved (or the saved text no longer parses). */
    fun load(): PairingLink? = prefs.getString(KEY_LINK, null)?.let(PairingLink::parse)

    /** Replace the saved link. */
    fun save(link: PairingLink) {
        prefs.edit().putString(KEY_LINK, link.toString()).apply()
    }
}
