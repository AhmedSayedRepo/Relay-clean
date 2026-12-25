package com.relay.agent.presentation

import org.junit.Assert.assertEquals
import org.junit.Test

class UpdateLogTest {
    @Test
    fun newestFirstAndAtMostEight() {
        var events = emptyList<UpdateEvent>()
        for (i in 1..10) events = withEvent(events, UpdateEvent(i * 1000L, "step$i", null))
        assertEquals(8, events.size)
        assertEquals("step10", events.first().step)
        assertEquals("step3", events.last().step)
    }

    @Test
    fun theSameOutcomeAgainOnlyMovesItsTime() {
        // A check every 2 minutes that meets the same refusal is one line, not eight.
        val first = withEvent(emptyList(), UpdateEvent(1_000L, "no_install_permission", null))
        val again = withEvent(first, UpdateEvent(2_000L, "no_install_permission", null))
        assertEquals(listOf(UpdateEvent(2_000L, "no_install_permission", null)), again)
        val other = withEvent(again, UpdateEvent(3_000L, "install_failed", "STATUS_FAILURE (x)"))
        assertEquals(2, other.size)
    }

    @Test
    fun androidsInstallStatusIsNamed() {
        assertEquals("STATUS_FAILURE_CONFLICT", installStatusName(5))
        assertEquals("STATUS_FAILURE_BLOCKED", installStatusName(2))
        assertEquals("STATUS_99", installStatusName(99))
    }
}
