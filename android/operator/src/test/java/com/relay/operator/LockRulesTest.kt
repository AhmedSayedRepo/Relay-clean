package com.relay.operator

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LockRulesTest {
    @Test
    fun locksOnlyTheAccountThatTurnedItOnWhileItsSessionIsKept() {
        assertTrue(mustLock("a@x.com", "a@x.com", true))
        assertTrue(mustLock("a@x.com", null, true))
        assertFalse(mustLock("a@x.com", "b@x.com", true))
        assertFalse(mustLock("a@x.com", "a@x.com", false))
        assertFalse(mustLock(null, "a@x.com", true))
    }

    @Test
    fun autoIsDarkFromSevenInTheEveningToSixInTheMorning() {
        assertFalse(darkLook("system", false, 18))
        assertTrue(darkLook("system", false, 19))
        assertTrue(darkLook(null, false, 5))
        assertFalse(darkLook(null, false, 6))
        assertTrue(darkLook("system", true, 12))
        assertFalse(darkLook("light", true, 23))
        assertTrue(darkLook("dark", false, 12))
    }
}
