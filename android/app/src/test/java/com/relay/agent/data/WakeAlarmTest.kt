package com.relay.agent.data

import android.app.AlarmManager
import android.app.Application
import android.content.Context
import android.os.SystemClock
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class)
class WakeAlarmTest {
    private val context: Context = ApplicationProvider.getApplicationContext()
    private val alarms = context.getSystemService(AlarmManager::class.java)

    @Test
    fun wakesThePhoneIn15MinutesEvenWhileItSleeps() {
        WakeAlarm.schedule(context)

        val alarm = shadowOf(alarms).nextScheduledAlarm
        assertNotNull(alarm)
        // A wakeup alarm that may fire in Doze: a coroutine delay stops
        // counting while the phone sleeps (phones silent for 2.5 hours, 20 Dec).
        assertEquals(AlarmManager.ELAPSED_REALTIME_WAKEUP, alarm!!.type)
        assertTrue(alarm.isAllowWhileIdle)
        assertEquals(SystemClock.elapsedRealtime() + WakeAlarm.INTERVAL_MILLIS, alarm.triggerAtMs)
        val target = shadowOf(alarm.operation).savedIntent.component?.className
        assertEquals(WakeReceiver::class.java.name, target)
    }

    @Test
    fun schedulingAgainKeepsOneAlarm() {
        WakeAlarm.schedule(context)
        WakeAlarm.schedule(context)

        assertEquals(1, shadowOf(alarms).scheduledAlarms.size)
    }

    @Test
    fun cancelRemovesTheAlarm() {
        WakeAlarm.schedule(context)
        WakeAlarm.cancel(context)

        assertNull(shadowOf(alarms).nextScheduledAlarm)
    }

    @Test
    fun aCycleRunsOnlyWhenNoneRanInTheLastFiveMinutes() {
        val now = 10_000_000L
        assertTrue(cycleDue(0L, now)) // none yet
        assertFalse(cycleDue(now - 60_000L, now))
        assertTrue(cycleDue(now - MIN_CYCLE_GAP_MILLIS, now))
        // The clock restarted with the phone: run rather than wait.
        assertTrue(cycleDue(now + 1_000L, now))
    }
}
