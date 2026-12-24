package com.storeat.repository

import com.storeat.model.ShelfLife

interface ShelfLifeRuleRepository {
    fun find(foodName: String): ShelfLife?
}