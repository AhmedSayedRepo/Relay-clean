package com.relay.operator

import android.content.Context
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_WEAK
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.core.content.edit
import androidx.fragment.app.FragmentActivity
import java.security.KeyStore

/**
 * Opening the app with a fingerprint or face, as the Mashaweer admin app does.
 * No password is kept: the phone keeps the session it already had, and this
 * only decides whether to show it. The portal turns it on from "My account".
 */
class AppLock(
    private val activity: FragmentActivity,
    private val web: WebView,
    private val restyle: () -> Unit
) {
    private val prefs = activity.getSharedPreferences("relay_lock", Context.MODE_PRIVATE)
    private val cookiePath = BuildConfig.RELAY_BASE_URL + "api/v1/auth/session"

    init {
        forgetSavedPassword()
    }

    fun mustLock(): Boolean = mustLock(
        prefs.getString(LOCKED_FOR, null),
        prefs.getString(SIGNED_IN, null),
        CookieManager.getInstance().getCookie(cookiePath)?.contains("$COOKIE=") == true
    )

    fun available(): Boolean = BiometricManager.from(activity)
        .canAuthenticate(BIOMETRIC_WEAK) == BiometricManager.BIOMETRIC_SUCCESS

    /** The phone's own prompt; [done] is told whether it was accepted. */
    fun ask(title: Int, done: (Boolean) -> Unit) {
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle(activity.getString(title))
            .setNegativeButtonText(activity.getString(R.string.cancel))
            .setAllowedAuthenticators(BIOMETRIC_WEAK)
            .build()
        BiometricPrompt(
            activity,
            ContextCompat.getMainExecutor(activity),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(
                    result: BiometricPrompt.AuthenticationResult
                ) = done(true)

                override fun onAuthenticationError(errorCode: Int, errString: CharSequence) =
                    done(false)
            }
        ).authenticate(info)
    }

    /** Signs out on this phone, so that only the password opens the account. */
    fun dropSession() {
        val cookies = CookieManager.getInstance()
        cookies.setCookie(
            cookiePath,
            "$COOKIE=; Max-Age=0; Path=/api/v1/auth; Secure; HttpOnly"
        )
        cookies.flush()
        prefs.edit { remove(SIGNED_IN) }
    }

    @JavascriptInterface
    fun lockState(email: String): String {
        val state = BiometricManager.from(activity).canAuthenticate(BIOMETRIC_WEAK)
        return when {
            state == BiometricManager.BIOMETRIC_ERROR_NONE_ENROLLED -> "empty"
            state != BiometricManager.BIOMETRIC_SUCCESS -> "none"
            prefs.getString(LOCKED_FOR, null) == account(email) -> "on"
            else -> "off"
        }
    }

    /** Turning it on asks for the fingerprint once, so a phone that can't read
     * it never locks the app. */
    @JavascriptInterface
    fun setLock(email: String, on: Boolean) {
        activity.runOnUiThread {
            if (!on) {
                prefs.edit { remove(LOCKED_FOR) }
                answer(true)
                return@runOnUiThread
            }
            ask(R.string.lock_confirm_title) { accepted ->
                if (accepted) {
                    prefs.edit {
                        putString(LOCKED_FOR, account(email))
                        putString(SIGNED_IN, account(email))
                    }
                }
                answer(accepted)
            }
        }
    }

    @JavascriptInterface
    fun signedIn(email: String) {
        prefs.edit { putString(SIGNED_IN, account(email)) }
    }

    @JavascriptInterface
    fun brand(color: String, text: String) {
        Look.saveBrand(activity, color, text)
        activity.runOnUiThread(restyle)
    }

    @JavascriptInterface
    fun theme(theme: String) {
        Look.saveTheme(activity, theme)
        activity.runOnUiThread(restyle)
    }

    private fun answer(ok: Boolean) {
        web.evaluateJavascript("window.__relayLock && window.__relayLock($ok)", null)
    }

    private fun account(email: String) = email.trim().lowercase()

    /** Earlier versions kept the email and password behind the fingerprint:
     * they are removed, as the lock needs neither. */
    private fun forgetSavedPassword() {
        val old = activity.getSharedPreferences("relay_login", Context.MODE_PRIVATE)
        if (old.all.isEmpty()) return
        old.edit { clear() }
        runCatching {
            KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
                .deleteEntry("relay-operator-login")
        }
    }

    private companion object {
        const val COOKIE = "relay_session"
        const val LOCKED_FOR = "locked_for"
        const val SIGNED_IN = "signed_in"
    }
}
