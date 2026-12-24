package com.storeat.repository

import com.storeat.model.Food
import com.storeat.model.FoodPage
import com.storeat.model.FoodQuery
import java.util.UUID

interface FoodRepository {
    fun insert(food: Food): Food
    fun findById(id: UUID): Food?
    fun findAll(query: FoodQuery): FoodPage
    fun update(food: Food): Boolean
    fun delete(id: UUID): Boolean
}