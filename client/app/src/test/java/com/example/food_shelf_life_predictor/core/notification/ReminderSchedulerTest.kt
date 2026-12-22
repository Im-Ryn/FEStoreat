package com.example.food_shelf_life_predictor.core.notification

import com.example.food_shelf_life_predictor.core.notification.ReminderScheduler
import java.time.LocalDateTime
import org.junit.Assert.assertEquals
import org.junit.Test

class ReminderSchedulerTest {

    @Test
    fun millisUntil_laterToday() {
        val now = LocalDateTime.of(2026, 11, 24, 6, 0)
        assertEquals(3_600_000L, ReminderScheduler.millisUntil(7, 0, now))
    }

    @Test
    fun millisUntil_exactlyNow_rollsToTomorrow() {
        val now = LocalDateTime.of(2026, 11, 24, 7, 0)
        assertEquals(86_400_000L, ReminderScheduler.millisUntil(7, 0, now))
    }

    @Test
    fun millisUntil_alreadyPassed_rollsToTomorrow() {
        val now = LocalDateTime.of(2026, 11, 24, 8, 30)
        assertEquals(81_000_000L, ReminderScheduler.millisUntil(7, 0, now))
    }
}
