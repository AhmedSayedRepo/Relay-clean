package com.relay.agent.presentation

import android.content.Context
import androidx.core.content.edit
import com.relay.agent.BuildConfig
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.Request

/** The app version the Relay server announces; null while it waits. */
fun announcedVersion(body: String): String? = runCatching {
    Json.parseToJsonElement(body).jsonObject["version"]?.jsonPrimitive?.contentOrNull
}.getOrNull()?.takeIf { it.matches(Regex("""\d{1,4}\.\d{1,4}\.\d{1,4}""")) }

/**
 * Whether to update in the background now: the server announced a newer
 * version, and the last try at that same version (download or install that
 * did not finish) is at least [AUTO_RETRY_MS] old.
 */
fun dueForUpdate(
    current: String,
    announced: String?,
    triedVersion: String?,
    triedAt: Long,
    now: Long
): Boolean {
    if (announced == null || !isNewer(current, announced)) return false
    if (triedVersion != announced) return true
    return now < triedAt || now - triedAt >= AUTO_RETRY_MS
}

const val AUTO_RETRY_MS = 60 * 60 * 1000L

/** How often the running app asks the server for a new version while the phone is awake. */
const val UPDATE_CHECK_MILLIS = 2 * 60 * 1000L

/**
 * Updates the app with nobody opening it: every [UPDATE_CHECK_MILLIS] while the
 * phone is awake, and at every check-in (every 15 minutes, asleep too), it asks
 * the Relay server which version to run. A minute after a deploy the server names
 * the new one; the app then takes its own file from Relay's release page,
 * downloads it and installs it (silently on Android 12+, see SelfInstaller).
 */
object AutoUpdate {
    /** One download at a time, whether started here or by the open app. */
    private val busy = Mutex()

    suspend fun runIfDue(context: Context) {
        if (!busy.tryLock()) return
        try {
            // Every outcome is kept for the check-in report (UpdateLog): on
            // 21 Dec phones stayed on 1.0.8 and nothing showed why.
            val canInstall = context.packageManager.canRequestPackageInstalls()
            val announced = announced().getOrElse { error ->
                UpdateLog.event(context, "check_failed", describe(error))
                return
            }
            UpdateLog.checked(context, announced, canInstall)
            if (announced == null || !isNewer(BuildConfig.VERSION_NAME, announced)) return
            if (!canInstall) {
                // Android's "Install unknown apps" is off for Relay.
                UpdateLog.event(context, "no_install_permission", announced)
                return
            }
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            val due = dueForUpdate(
                BuildConfig.VERSION_NAME,
                announced,
                prefs.getString(TRIED_VERSION, null),
                prefs.getLong(TRIED_AT, 0),
                System.currentTimeMillis()
            )
            if (!due) return
            // The phone's own file may not be on the release page yet (the
            // build runs after the deploy): nothing tried, ask again later.
            val release = latestRelease().getOrElse { error ->
                UpdateLog.event(context, "release_check_failed", describe(error))
                return
            }
            if (release == null || !isNewer(BuildConfig.VERSION_NAME, release.version)) {
                UpdateLog.event(context, "no_release_file", release?.version ?: announced)
                return
            }
            prefs.edit {
                putString(TRIED_VERSION, announced)
                putLong(TRIED_AT, System.currentTimeMillis())
            }
            val apk = download(context, release) { _, _ -> } ?: run {
                UpdateLog.event(context, "download_failed", release.version)
                return
            }
            withContext(Dispatchers.IO) {
                try {
                    SelfInstaller.install(context, apk)
                    UpdateLog.event(context, "install_started", release.version)
                } catch (error: Exception) {
                    UpdateLog.event(context, "install_failed", describe(error))
                }
            }
        } finally {
            busy.unlock()
        }
    }

    private fun describe(error: Throwable): String =
        "${error.javaClass.simpleName}: ${error.message.orEmpty()}".take(200)

    /** The open app's update: waits for a background one already running. */
    suspend fun downloadAndInstall(
        context: Context,
        release: AppRelease,
        progress: (Long, Long) -> Unit
    ): File? = busy.withLock {
        val apk = download(context, release, progress) ?: return@withLock null
        withContext(Dispatchers.IO) { SelfInstaller.install(context, apk) }
        apk
    }

    /** The version the server names; null while it waits; a failure when unreachable. */
    private suspend fun announced(): Result<String?> = withContext(Dispatchers.IO) {
        runCatching {
            val url = BuildConfig.RELAY_BASE_URL.toHttpUrl().newBuilder()
                .addPathSegments("api/v1/app-update").build()
            updateHttp.newCall(Request.Builder().url(url).get().build()).execute().use {
                check(it.isSuccessful) { "HTTP ${it.code}" }
                announcedVersion(it.body?.string().orEmpty())
            }
        }
    }

    private const val PREFS = "relay_auto_update"
    private const val TRIED_VERSION = "tried_version"
    private const val TRIED_AT = "tried_at"
}
