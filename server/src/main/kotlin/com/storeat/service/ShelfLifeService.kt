package com.storeat.service

import com.storeat.model.FoodStatus
import java.time.Clock
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit

// Users are in Indonesia; the Docker container runs in UTC, which would make "today" lag by up to 7 hours.
class ShelfLifeService(private val clock: Clock = Clock.system(ZoneId.of("Asia/Jakarta"))) {

    fun today(): LocalDate = LocalDate.now(clock)

    fun calculateExpiryDate(storageDate: LocalDate, estimatedDaysLeft: Int): LocalDate =
        storageDate.plusDays(estimatedDaysLeft.toLong())

    fun daysLeft(expiryDate: LocalDate): Int =
        ChronoUnit.DAYS.between(today(),expiryDate).toInt()

    fun status(daysLeft: Int): FoodStatus = when{
        daysLeft <= 0 -> FoodStatus.EXPIRED
        daysLeft <= CRITICAL_DAYS -> FoodStatus.CRITICAL
        daysLeft <= EXPIRING_SOON_DAYS -> FoodStatus.EXPIRING_SOON
        else -> FoodStatus.FRESH
    }

    companion object{
        const val CRITICAL_DAYS = 2
        const val EXPIRING_SOON_DAYS = 5
        // Bigger values push expiry_date past Postgres's DATE limit and turn a 422 into a 500.
        const val MAX_ESTIMATED_DAYS = 3650
        // Below this the DL model treats the food as spoiled (is_spoiled), so it may not be stored.
        const val MIN_FRESHNESS_SCORE = 0.30
    }
}