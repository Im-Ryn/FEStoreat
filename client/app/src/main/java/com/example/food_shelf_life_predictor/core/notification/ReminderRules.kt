package com.example.food_shelf_life_predictor.core.notification

import com.example.food_shelf_life_predictor.features.inventory.FoodItem
import com.example.food_shelf_life_predictor.features.inventory.scan.labelFor

/**
 * Pengingat dikirim untuk makanan yang sisa harinya H-2 atau kurang (termasuk yang sudah lewat).
 * Jangan memakai `status`: backend memakai batas expiring_soon sendiri (days_left <= 3).
 */
const val REMINDER_THRESHOLD_DAYS = 2

fun FoodItem.needsReminder(): Boolean = daysLeft <= REMINDER_THRESHOLD_DAYS

/** Konsisten dengan kartu makanan: 0 hari berarti "hari ini". */
fun reminderText(daysLeft: Int): String = when {
    daysLeft < 0 -> "sudah kedaluwarsa"
    daysLeft == 0 -> "kedaluwarsa hari ini"
    else -> "sisa $daysLeft hari"
}

/** Contoh: "Tomat Segar (Chiller): sisa 2 hari". */
fun reminderLine(item: FoodItem): String =
    "${labelFor(item.name)} (${item.storageLocation.label}): ${reminderText(item.daysLeft)}"

/** Contoh: "1 sudah kedaluwarsa, 1 kedaluwarsa hari ini, 2 hampir kedaluwarsa". */
fun reminderTitle(foods: List<FoodItem>): String {
    val expired = foods.count { it.daysLeft < 0 }
    val today = foods.count { it.daysLeft == 0 }
    val soon = foods.count { it.daysLeft > 0 }
    return buildList {
        if (expired > 0) add("$expired sudah kedaluwarsa")
        if (today > 0) add("$today kedaluwarsa hari ini")
        if (soon > 0) add("$soon hampir kedaluwarsa")
    }.joinToString(", ")
}
