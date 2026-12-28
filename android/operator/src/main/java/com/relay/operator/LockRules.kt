package com.relay.operator

/** A short trip (a phone call, copying a number) does not lock the app again. */
const val LOCK_AFTER_MS = 2 * 60_000L

/**
 * Whether the app must ask for the fingerprint: the lock was turned on for an
 * account, that account is the one signed in here, and its session is kept.
 */
fun mustLock(lockedFor: String?, signedIn: String?, sessionKept: Boolean): Boolean =
    sessionKept && lockedFor != null && (signedIn == null || signedIn == lockedFor)

/**
 * The portal's theme choice as the app draws it: "Auto" is dark when the phone
 * is in dark mode, and by itself from 7 in the evening to 6 in the morning.
 */
fun darkLook(theme: String?, phoneDark: Boolean, hour: Int): Boolean = when (theme) {
    "dark" -> true
    "light" -> false
    else -> phoneDark || hour >= 19 || hour < 6
}
