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
    fun critical_isRedAtTwoDaysOrLess() {
        assertTrue(food(-1).isCritical())
        assertTrue(food(0).isCritical())
        assertTrue(food(2).isCritical())
        assertFalse(food(3).isCritical())
    }

    @Test
    fun attention_isYellowFromThreeToFiveDays() {
        assertFalse(food(2).isAttention())
        assertTrue(food(3).isAttention())
        assertTrue(food(5).isAttention())
        assertFalse(food(6).isAttention())
    }

    @Test
    fun needsReminder_coversRedAndYellowOnly() {
        assertTrue(food(-1).needsReminder())
        assertTrue(food(2).needsReminder())
        assertTrue(food(3).needsReminder())
        assertTrue(food(5).needsReminder())
        assertFalse(food(6).needsReminder())
    }

    @Test
    fun needsReminder_ignoresBackendStatus() {
        assertTrue(food(5, status = FoodStatus.FRESH).needsReminder())
        assertFalse(food(6, status = FoodStatus.EXPIRING_SOON).needsReminder())
    }

    @Test
    fun reminderDigest_summarizesRedAndYellow() {
        val foods = listOf(food(-1), food(0), food(2), food(3), food(5))
        assertEquals(
            "Ada 3 bahan kritis (≤ 2 hari) & 2 bahan perlu diperhatikan. Yuk cek Eat Me First!",
            reminderDigest(foods)
        )
        assertEquals(
            "Ada 1 bahan kritis (≤ 2 hari). Yuk cek Eat Me First!",
            reminderDigest(listOf(food(1)))
        )
        assertEquals(
            "Ada 1 bahan perlu diperhatikan. Yuk cek Eat Me First!",
            reminderDigest(listOf(food(4)))
        )
        assertEquals("", reminderDigest(emptyList()))
    }

    @Test
    fun reminderLine_usesIndonesianLabel() {
        assertEquals("Tomat Segar (Chiller): sisa 2 hari", reminderLine(food(2, name = "Tomato")))
        assertEquals("Tomat Segar (Chiller): kedaluwarsa hari ini", reminderLine(food(0, name = "Tomato")))
    }
}
