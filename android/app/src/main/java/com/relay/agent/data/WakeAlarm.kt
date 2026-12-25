package com.relay.agent.data

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.PowerManager
import android.os.SystemClock
import com.relay.agent.RelayApplication
import com.relay.agent.presentation.AutoUpdate
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/** The shortest time between two connection cycles, whatever started them. */
const val MIN_CYCLE_GAP_MILLIS = 5L * 60 * 1000

/**
 * Whether a connection cycle should run now: none ran yet, the last one is at
 * least [MIN_CYCLE_GAP_MILLIS] old, or the clock went back (the phone restarted).
 * Times are [SystemClock.elapsedRealtime].
 */
fun cycleDue(lastCycleAt: Long, now: Long): Boolean =
    lastCycleAt == 0L || now < lastCycleAt || now - lastCycleAt >= MIN_CYCLE_GAP_MILLIS

/**
 * Wakes the phone every 15 minutes to connect to Relay, even in deep sleep.
 *
 * The keep-connected loop waited with a coroutine delay, a timer that stops
 * counting while the phone sleeps, and WorkManager's 15-minute job is put off
 * by Doze for an hour or more. On 20 Dec phones with the app running and
 * battery set to Unrestricted were silent for up to 2.5 hours, and bank SMS
 * waited two hours. An allow-while-idle wakeup alarm fires in Doze too; it
 * needs no permission (an exact alarm would).
 */
object WakeAlarm {
    const val INTERVAL_MILLIS = 15L * 60 * 1000

    fun schedule(context: Context) {
        val alarms = context.getSystemService(AlarmManager::class.java) ?: return
        alarms.setAndAllowWhileIdle(
            AlarmManager.ELAPSED_REALTIME_WAKEUP,
            SystemClock.elapsedRealtime() + INTERVAL_MILLIS,
            operation(context)
        )
    }

    fun cancel(context: Context) {
        context.getSystemService(AlarmManager::class.java)?.cancel(operation(context))
    }

    private fun operation(context: Context): PendingIntent = PendingIntent.getBroadcast(
        context,
        0,
        Intent(context, WakeReceiver::class.java),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
    )
}

/**
 * Runs [block] with the phone's processor held awake, for [timeoutMillis] at
 * most: without it the phone may fall asleep again mid-request.
 */
suspend fun <T> keepingAwake(context: Context, timeoutMillis: Long, block: suspend () -> T): T {
    val lock = context.getSystemService(PowerManager::class.java)
        ?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "relay:connect")
        ?.apply {
            setReferenceCounted(false)
            acquire(timeoutMillis)
        }
    try {
        return block()
    } finally {
        if (lock?.isHeld == true) lock.release()
    }
}

/** The alarm's work: book the next wake first, so the chain never breaks, then connect. */
class WakeReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = RelayApplication.from(context)
        WakeAlarm.schedule(context)
        val pending = goAsync()
        app.applicationScope.launch {
            keepingAwake(context, CYCLE_LIMIT_MILLIS + UPDATE_LIMIT_MILLIS + AWAKE_MARGIN_MILLIS) {
                val cycle = try {
                    if (app.store.read().credentials == null) {
                        WakeAlarm.cancel(context)
                        null
                    } else {
                        app.applicationScope.launch { app.connectCycle() }.also {
                            // Hold the broadcast while the cycle runs, never near
                            // Android's limit; the wake lock keeps the phone awake after.
                            withTimeoutOrNull(BROADCAST_HOLD_MILLIS) { it.join() }
                        }
                    }
                } finally {
                    pending.finish()
                }
                if (cycle != null) {
                    cycle.join()
                    withTimeoutOrNull(UPDATE_LIMIT_MILLIS) {
                        runCatching { AutoUpdate.runIfDue(context.applicationContext) }
                    }
                }
            }
        }
    }

    private companion object {
        const val BROADCAST_HOLD_MILLIS = 50_000L
        const val AWAKE_MARGIN_MILLIS = 30_000L
    }
}
