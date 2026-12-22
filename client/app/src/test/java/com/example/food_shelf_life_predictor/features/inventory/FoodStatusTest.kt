package com.example.food_shelf_life_predictor.features.inventory

import org.junit.Assert.assertEquals
import org.junit.Test

class FoodStatusTest {
    @Test
    fun fromApi_mapsCritical() {
        assertEquals(FoodStatus.CRITICAL, FoodStatus.fromApi("critical"))
        assertEquals(FoodStatus.EXPIRED, FoodStatus.fromApi("expired"))
        assertEquals(FoodStatus.FRESH, FoodStatus.fromApi("nilai-tidak-dikenal"))
    }
}
