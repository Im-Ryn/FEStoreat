package com.example.food_shelf_life_predictor.features.inventory.scan

import com.example.food_shelf_life_predictor.features.inventory.StorageLocation
import com.example.food_shelf_life_predictor.features.inventory.data.PredictionDto
import com.example.food_shelf_life_predictor.features.inventory.data.StorageRecommendationDto

const val CONFIDENCE_THRESHOLD = 0.60
const val FRESHNESS_THRESHOLD = 0.30

data class FoodClass(
    val key: String,
    val label: String,
    val category: String,
    val recommended: StorageLocation,
    /** Estimasi hari per zona. Zona yang tidak ada di map tidak ditampilkan. */
    val shelfDays: Map<StorageLocation, Int>
)

private fun shelf(chiller: Int? = null, freezer: Int? = null, pantry: Int? = null): Map<StorageLocation, Int> =
    buildMap {
        chiller?.let { put(StorageLocation.CHILLER, it) }
        freezer?.let { put(StorageLocation.FREEZER, it) }
        pantry?.let { put(StorageLocation.ROOM, it) }
    }

// 10 kelas resmi. Angka hari hanya dipakai untuk mode manual (server tidak terjangkau).
// PLACEHOLDER: samakan dengan data tim ML. Angka di desain: Apple 21, Banana pantry 5,
// Beef 3, Carrot 14, Chicken 2, Cucumber 7, Mango 7.
val FOOD_CLASSES = listOf(
    FoodClass("Apple", "Apel", "Buah", StorageLocation.CHILLER, shelf(chiller = 21, freezer = 240, pantry = 7)),
    FoodClass("Banana", "Pisang", "Buah", StorageLocation.ROOM, shelf(chiller = 7, freezer = 90, pantry = 5)),
    FoodClass("Beef", "Daging Sapi", "Protein Hewani", StorageLocation.CHILLER, shelf(chiller = 3, freezer = 180)),
    FoodClass("Carrot", "Wortel", "Sayuran", StorageLocation.CHILLER, shelf(chiller = 14, freezer = 240, pantry = 3)),
    FoodClass("Chicken", "Daging Ayam", "Protein Hewani", StorageLocation.CHILLER, shelf(chiller = 2, freezer = 180)),
    FoodClass("Cucumber", "Mentimun", "Sayuran", StorageLocation.CHILLER, shelf(chiller = 7, pantry = 2)),
    FoodClass("Mango", "Mangga", "Buah", StorageLocation.CHILLER, shelf(chiller = 7, freezer = 180, pantry = 3)),
    FoodClass("Orange", "Jeruk", "Buah", StorageLocation.CHILLER, shelf(chiller = 21, freezer = 90, pantry = 7)),
    FoodClass("Potato", "Kentang", "Sayuran", StorageLocation.ROOM, shelf(chiller = 14, pantry = 21)),
    FoodClass("Tomato", "Tomat", "Sayuran", StorageLocation.CHILLER, shelf(chiller = 7, freezer = 30, pantry = 3))
)

fun labelFor(key: String) = FOOD_CLASSES.firstOrNull { it.key == key }?.label ?: key

fun foodClassFor(key: String?): FoodClass? = FOOD_CLASSES.firstOrNull { it.key == key }

/** Prediksi buatan untuk mode manual (tanpa AI). */
fun manualPrediction(key: String?): PredictionDto = PredictionDto(
    detectedFood = key.orEmpty(),
    confidence = 0.0,
    freshnessScore = 1.0, // tidak dikirim ke server saat manual, lihat ScanViewModel.save
    storageRecommendations = foodClassFor(key)?.shelfDays
        ?.map { (loc, days) -> StorageRecommendationDto(loc.apiValue, days) }
        .orEmpty()
)
