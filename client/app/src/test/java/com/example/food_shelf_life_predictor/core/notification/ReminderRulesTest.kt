package com.example.food_shelf_life_predictor.core.notification

import com.example.food_shelf_life_predictor.features.inventory.FoodItem
import com.example.food_shelf_life_predictor.features.inventory.FoodStatus
import com.example.food_shelf_life_predictor.features.inventory.StorageLocation
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ReminderRulesTest {

    private fun food(
        daysLeft: Int,
        name: String = "Tomato",
        status: FoodStatus = FoodStatus.FRESH
    ) = FoodItem(
        id = "id-$daysLeft",
        name = name,
        storageLocation = StorageLocation.CHILLER,
        storageDate = "2026-11-24",
        freshnessScore = 0.8,
        estimatedDaysLeft = 7,
        expiryDate = "2026-12-01",
        daysLeft = daysLeft,
        status = status
    )

    @Test
    fun reminderText_coversEachBoundary() {
        assertEquals("sudah kedaluwarsa", reminderText(-1))
        assertEquals("kedaluwarsa hari ini", reminderText(0))
        assertEquals("sisa 1 hari", reminderText(1))
        assertEquals("sisa 2 hari", reminderText(2))
        assertEquals("sisa 3 hari", reminderText(3))
    }

    @Test
    fun needsReminder_isInclusiveAtTwoDays() {
        assertTrue(food(-1).needsReminder())
        assertTrue(food(0).needsReminder())
        assertTrue(food(1).needsReminder())
        assertTrue(food(2).needsReminder())
        assertFalse(food(3).needsReminder())
    }

    @Test
    fun needsReminder_ignoresBackendStatus() {
        assertTrue(food(2, status = FoodStatus.FRESH).needsReminder())
        assertFalse(food(3, status = FoodStatus.EXPIRING_SOON).needsReminder())
    }

    @Test
    fun reminderTitle_groupsExpiredTodayAndSoon() {
        val foods = listOf(food(-1), food(0), food(1), food(2))
        assertEquals(
            "1 sudah kedaluwarsa, 1 kedaluwarsa hari ini, 2 hampir kedaluwarsa",
            reminderTitle(foods)
        )
        assertEquals("1 kedaluwarsa hari ini", reminderTitle(listOf(food(0))))
    }

    @Test
    fun reminderLine_usesIndonesianLabel() {
        assertEquals("Tomat Segar (Chiller): sisa 2 hari", reminderLine(food(2, name = "Tomato")))
        assertEquals("Tomat Segar (Chiller): kedaluwarsa hari ini", reminderLine(food(0, name = "Tomato")))
    }
}
