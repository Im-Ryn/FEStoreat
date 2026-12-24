package com.storeat.service

import com.storeat.model.Food
import com.storeat.model.FoodResponse
import java.time.temporal.ChronoUnit

fun Food.toResponse(shelfLife: ShelfLifeService): FoodResponse {
    val daysLeft = shelfLife.daysLeft(expiryDate)
    return FoodResponse(
        id = id.toString(),
        name = name,
        storageLocation = storageLocation.value,
        storageDate = storageDate.toString(),
        freshnessScore = freshnessScore,
        estimatedDaysLeft = estimatedDaysLeft,
        expiryDate = expiryDate.toString(),
        daysLeft = daysLeft,
        status = shelfLife.status(daysLeft),
        createdAt = createdAt.truncatedTo(ChronoUnit.SECONDS).toString(),
        updatedAt = updatedAt.truncatedTo(ChronoUnit.SECONDS).toString()
    )
}