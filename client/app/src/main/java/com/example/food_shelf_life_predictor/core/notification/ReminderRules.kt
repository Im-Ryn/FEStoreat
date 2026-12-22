package com.example.food_shelf_life_predictor.core.notification

import com.example.food_shelf_life_predictor.features.inventory.FoodItem
import com.example.food_shelf_life_predictor.features.inventory.scan.labelFor

/** Merah / Kritis: sisa hari <= 2 (termasuk yang sudah lewat). */
const val CRITICAL_MAX_DAYS = 2

/** Kuning / Perhatian: sisa 3 sampai 5 hari. Di atas ini (> 5 hari) Hijau dan tidak diingatkan. */
const val ATTENTION_MAX_DAYS = 5

fun FoodItem.isCritical(): Boolean = daysLeft <= CRITICAL_MAX_DAYS
fun FoodItem.isAttention(): Boolean = daysLeft in (CRITICAL_MAX_DAYS + 1)..ATTENTION_MAX_DAYS

/** Perlu masuk pengingat: Merah atau Kuning. Jangan memakai `status` dari backend. */
fun FoodItem.needsReminder(): Boolean = daysLeft <= ATTENTION_MAX_DAYS

/** Konsisten dengan kartu makanan: 0 hari berarti "hari ini". */
fun reminderText(daysLeft: Int): String = when {
    daysLeft < 0 -> "sudah kedaluwarsa"
    daysLeft == 0 -> "kedaluwarsa hari ini"
    else -> "sisa $daysLeft hari"
}

/** Contoh: "Tomat Segar (Chiller): sisa 2 hari". */
fun reminderLine(item: FoodItem): String =
    "${labelFor(item.name)} (${item.storageLocation.label}): ${reminderText(item.daysLeft)}"

/** Ringkasan harian. Contoh: "Ada 2 bahan kritis (≤ 2 hari) & 1 bahan perlu diperhatikan. Yuk cek Eat Me First!" */
fun reminderDigest(foods: List<FoodItem>): String {
    val critical = foods.count { it.isCritical() }
    val attention = foods.count { it.isAttention() }
    val parts = buildList {
        if (critical > 0) add("$critical bahan kritis (≤ $CRITICAL_MAX_DAYS hari)")
        if (attention > 0) add("$attention bahan perlu diperhatikan")
    }
    if (parts.isEmpty()) return ""
    return "Ada ${parts.joinToString(" & ")}. Yuk cek Eat Me First!"
}
