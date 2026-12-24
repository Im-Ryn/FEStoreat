package com.storeat.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

enum class StorageZone(val value: String) {
    CHILLER("chiller"),
    FREEZER("freezer"),
    PANTRY("pantry");

    companion object{
        fun fromValue(raw: String): StorageZone? =
            entries.firstOrNull { it.value == raw }
    }
}

object FoodCatalog{

    val NAMES = listOf(
        "Apple", "Banana", "Beef", "Carrot", "Chicken",
        "Cucumber", "Mango", "Orange", "Potato", "Tomato"
    )

    fun canonical(raw: String): String? =
        NAMES.firstOrNull {it.equals(raw.trim(), ignoreCase = true)}
}

@Serializable
enum class FoodStatus {
    @SerialName("fresh") FRESH,
    @SerialName("expiring_soon") EXPIRING_SOON,
    @SerialName("critical") CRITICAL,
    @SerialName("expired") EXPIRED
}