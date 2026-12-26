package com.relay.agent.presentation

import android.content.Context
import androidx.core.content.edit

/** Light, dark, or by the clock; the same three the web console offers. */
object AppTheme {
    private const val PREFS = "relay_ui"
    private const val KEY = "theme"
    const val LIGHT = "light"
    const val DARK = "dark"
    const val AUTO = "auto"

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun current(context: Context): String = prefs(context).getString(KEY, AUTO) ?: AUTO

    fun choose(context: Context, theme: String) {
        prefs(context).edit { putString(KEY, theme) }
    }

    /** [auto] is what the clock and the phone say now. */
    fun isDark(theme: String, auto: Boolean): Boolean = when (theme) {
        LIGHT -> false
        DARK -> true
        else -> auto
    }
}
