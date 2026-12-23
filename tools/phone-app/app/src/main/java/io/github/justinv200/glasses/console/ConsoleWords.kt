// The words the native screens show for each console problem. Words, never colour alone:
// not everyone sees colour, and the console's own pages follow the same rule.
package io.github.justinv200.glasses.console

/** Shown while the app asks the PC for a login key. */
const val CONNECTING_WORDS = "Connecting to the PC…"

/**
 * One line saying what went wrong and what to do about it.
 *
 * @param reply A reply that isn't Paired or LoginKey.
 * @return The words for the pairing or "can't reach the PC" screen.
 */
fun problemWords(reply: ConsoleReply): String = when (reply) {
    ConsoleReply.Unreachable ->
        "Can't reach the PC. Tailscale may be off on this phone, or the PC is off or asleep."
    ConsoleReply.DoorShut ->
        "The PC answered, but phone access is off (or the console isn't running)."
    ConsoleReply.PageRebuilding ->
        "The console is rebuilding its phone page (or it isn't built yet). It should be back shortly."
    ConsoleReply.PhonesFileUnreadable ->
        "The PC can't read its list of paired phones just now, so nothing changed here. " +
            "console doctor on the PC says more."
    ConsoleReply.NotPaired ->
        "This phone isn't paired: the PC unpaired it, or it went 30 days unused. Pair it again."
    ConsoleReply.BadPairingKey ->
        "The PC said that pairing link is wrong, used or expired (links last 10 minutes). " +
            "Run console phone pair again."
    ConsoleReply.LockedOut ->
        "Phone sign-in is locked for 10 minutes after too many wrong keys."
    ConsoleReply.TurnedAway ->
        "The PC turned this phone away: it only answers your own Tailscale login at its own address."
    ConsoleReply.BadCertificate ->
        "The PC's HTTPS certificate wasn't valid, so the page wasn't opened."
    is ConsoleReply.Odd -> "The PC gave an unexpected answer (HTTP ${reply.code})."
    is ConsoleReply.Paired, is ConsoleReply.LoginKey -> "Connected to the PC."
}

/**
 * The retry line under a problem.
 *
 * @param delayMs How long until the next try.
 */
fun retryWords(delayMs: Long): String = "Trying again in ${(delayMs + 999) / 1000} s."
