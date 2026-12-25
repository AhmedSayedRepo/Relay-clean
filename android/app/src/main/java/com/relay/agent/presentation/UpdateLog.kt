package com.relay.agent.presentation

import android.content.Context
import android.content.pm.PackageInstaller
import androidx.core.content.edit
import java.time.Instant
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put

/** One step of an update attempt: what happened, and Android's words if any. */
data class UpdateEvent(val at: Long, val step: String, val detail: String?)

private const val MAX_EVENTS = 8
private const val MAX_DETAIL = 200

/** [event] added newest first; the same outcome as the newest only moves its time. */
fun withEvent(events: List<UpdateEvent>, event: UpdateEvent): List<UpdateEvent> {
    val newest = events.firstOrNull()
    val rest = if (newest != null && newest.step == event.step && newest.detail == event.detail) {
        events.drop(1)
    } else {
        events
    }
    return (listOf(event) + rest).take(MAX_EVENTS)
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

/**
 * What the app's background update did, sent with each check-in (1.1.1+):
 * the last check (what the server announced, whether Android lets the app
 * install) and its last steps, each with Android's own reason. On 21 Dec the
 * phones stayed on an old version and nothing showed why.
 */
object UpdateLog {
    private const val PREFS = "relay_update_log"
    private const val CHECKED_AT = "checked_at"
    private const val ANNOUNCED = "announced"
    private const val CAN_INSTALL = "can_install"
    private const val EVENTS = "events"

    fun checked(context: Context, announced: String?, canInstall: Boolean) {
        prefs(context).edit {
            putLong(CHECKED_AT, System.currentTimeMillis())
            if (announced == null) remove(ANNOUNCED) else putString(ANNOUNCED, announced)
            putBoolean(CAN_INSTALL, canInstall)
        }
    }

    @Synchronized
    fun event(context: Context, step: String, detail: String? = null) {
        val event = UpdateEvent(System.currentTimeMillis(), step, detail?.take(MAX_DETAIL))
        val events = withEvent(read(context), event)
        prefs(context).edit { putString(EVENTS, encode(events)) }
    }

    /** The report for the check-in; null before the first check. */
    fun report(context: Context): JsonObject? {
        val prefs = prefs(context)
        val checkedAt = prefs.getLong(CHECKED_AT, 0)
        val events = read(context)
        if (checkedAt == 0L && events.isEmpty()) return null
        return buildJsonObject {
            if (checkedAt > 0) put("checked_at", iso(checkedAt))
            prefs.getString(ANNOUNCED, null)?.let { put("announced", it) }
            if (prefs.contains(CAN_INSTALL)) {
                put("can_install", prefs.getBoolean(CAN_INSTALL, false))
            }
            put("events", encodeArray(events))
        }
    }

    private fun read(context: Context): List<UpdateEvent> = runCatching {
        val text = prefs(context).getString(EVENTS, null) ?: return emptyList()
        Json.parseToJsonElement(text).jsonArray.mapNotNull { item ->
            val fields = item.jsonObject
            val at = fields["at"]?.jsonPrimitive?.longOrNull ?: return@mapNotNull null
            val step = fields["step"]?.jsonPrimitive?.contentOrNull ?: return@mapNotNull null
            UpdateEvent(at, step, fields["detail"]?.jsonPrimitive?.contentOrNull)
        }
    }.getOrDefault(emptyList())

    private fun encode(events: List<UpdateEvent>): String = buildJsonArray {
        events.forEach { event ->
            add(
                buildJsonObject {
                    put("at", event.at)
                    put("step", event.step)
                    event.detail?.let { put("detail", it) }
                }
            )
        }
    }.toString()

    private fun encodeArray(events: List<UpdateEvent>) = buildJsonArray {
        events.forEach { event ->
            add(
                buildJsonObject {
                    put("at", iso(event.at))
                    put("step", event.step)
                    event.detail?.let { put("detail", it) }
                }
            )
        }
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun iso(millis: Long): String = Instant.ofEpochMilli(millis).toString()
}
