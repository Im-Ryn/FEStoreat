package com.storeat.model

import java.time.Instant
import java.time.LocalDate
import java.util.UUID

data class Food(
    val id: UUID,
    val name: String,
    val storageLocation: StorageZone,
    val storageDate: LocalDate,
    val freshnessScore: Double?,
    val estimatedDaysLeft: Int,
    val expiryDate: LocalDate,
    val createdAt: Instant,
    val updatedAt: Instant
)

data class FoodQuery(
    val storageLocation: StorageZone?,
    val expiryFrom: LocalDate?,
    val expiryTo: LocalDate?,
    val limit: Int,
    val offset: Long
)

data class FoodPage(val items: List<Food>, val totalItems: Long)

data class ShelfLife(val freezer: Int, val chiller: Int, val pantry: Int) {
    fun daysFor(option: StorageZone): Int = when (option) {
        StorageZone.FREEZER -> freezer
        StorageZone.CHILLER -> chiller
        StorageZone.PANTRY -> pantry
    }
}