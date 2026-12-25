package com.relay.agent.presentation

import com.relay.agent.presentation.theme.autoDark
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AutoDarkTest {
    @Test
    fun darkFromSevenInTheEveningToSixInTheMorning() {
        assertFalse(autoDark(false, 18))
        assertTrue(autoDark(false, 19))
        assertTrue(autoDark(false, 5))
        assertFalse(autoDark(false, 6))
        assertTrue(autoDark(true, 12))
    }
}
