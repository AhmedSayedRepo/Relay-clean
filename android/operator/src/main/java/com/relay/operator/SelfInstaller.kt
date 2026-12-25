package com.relay.operator

import android.annotation.SuppressLint
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build
import androidx.core.content.IntentCompat
import java.io.File

/**
 * Installs a downloaded Relay Operator update with Android's PackageInstaller
 * instead of opening the installer screen. Android 12 and later install it
 * with nobody tapping anything (the app updates itself and holds
 * UPDATE_PACKAGES_WITHOUT_USER_ACTION); Android 8 to 11 still show their one
 * "Update" question, while the app is open.
 */
object SelfInstaller {
    /** The app is on screen: a confirmation, if Android wants one, opens now. */
    @Volatile var foreground = false

    /**
     * Android's answer to the last install, for the update window: on 21 Dec
     * it said "Installing the update…" for good while Android had refused it.
     * Called with the status and Android's message; not for a success, which
     * closes the app.
     */
    @Volatile var onResult: ((status: Int, message: String?) -> Unit)? = null

    fun install(context: Context, apk: File) {
        val installer = context.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(
            PackageInstaller.SessionParams.MODE_FULL_INSTALL
        ).apply {
            setAppPackageName(context.packageName)
            setSize(apk.length())
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
            }
        }
        val id = installer.createSession(params)
        try {
            installer.openSession(id).use { session ->
                apk.inputStream().use { input ->
                    session.openWrite("relay-operator.apk", 0, apk.length()).use { output ->
                        input.copyTo(output, 64 * 1024)
                        session.fsync(output)
                    }
                }
                val result = PendingIntent.getBroadcast(
                    context,
                    id,
                    Intent(context, InstallResultReceiver::class.java)
                        .setPackage(context.packageName),
                    resultFlags()
                )
                session.commit(result.intentSender)
            }
        } catch (error: Exception) {
            runCatching { installer.abandonSession(id) }
            throw error
        }
    }

    // Mutable: Android adds the result (and any confirmation) to it. The flag
    // is a plain number that Android 8-11 ignore (they are mutable anyway).
    @SuppressLint("InlinedApi")
    private fun resultFlags() = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE
}

/** PackageInstaller's status code by its constant's name. */
fun installStatusName(status: Int): String = when (status) {
    PackageInstaller.STATUS_PENDING_USER_ACTION -> "STATUS_PENDING_USER_ACTION"
    PackageInstaller.STATUS_SUCCESS -> "STATUS_SUCCESS"
    PackageInstaller.STATUS_FAILURE -> "STATUS_FAILURE"
    PackageInstaller.STATUS_FAILURE_BLOCKED -> "STATUS_FAILURE_BLOCKED"
    PackageInstaller.STATUS_FAILURE_ABORTED -> "STATUS_FAILURE_ABORTED"
    PackageInstaller.STATUS_FAILURE_INVALID -> "STATUS_FAILURE_INVALID"
    PackageInstaller.STATUS_FAILURE_CONFLICT -> "STATUS_FAILURE_CONFLICT"
    PackageInstaller.STATUS_FAILURE_STORAGE -> "STATUS_FAILURE_STORAGE"
    PackageInstaller.STATUS_FAILURE_INCOMPATIBLE -> "STATUS_FAILURE_INCOMPATIBLE"
    PackageInstaller.STATUS_FAILURE_TIMEOUT -> "STATUS_FAILURE_TIMEOUT"
    else -> "STATUS_$status"
}

/** Android's answer to an install: "ask the person" opens the question; a refusal is shown. */
class InstallResultReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val status = intent.getIntExtra(
            PackageInstaller.EXTRA_STATUS,
            PackageInstaller.STATUS_FAILURE
        )
        val message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)
        if (status == PackageInstaller.STATUS_SUCCESS) return
        if (status != PackageInstaller.STATUS_PENDING_USER_ACTION) {
            SelfInstaller.onResult?.invoke(status, message)
            return
        }
        // In the background it waits: the next opening updates with its question.
        if (!SelfInstaller.foreground) return
        val confirm = IntentCompat.getParcelableExtra(
            intent,
            Intent.EXTRA_INTENT,
            Intent::class.java
        ) ?: return
        try {
            context.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (error: RuntimeException) {
            SelfInstaller.onResult?.invoke(
                status,
                "Android's question could not open: ${error.javaClass.simpleName}"
            )
        }
    }
}
