package com.storeat.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class ErrorResponse(
    val error: ErrorBody
)

@Serializable
data class HealthResponse(
    val status: String,
    val service: String
)

@Serializable
data class ErrorBody(
    val code: String,
    val message: String
)

@Serializable
data class CreateFoodRequest(
    val name: String? = null,
    @SerialName("storage_location") val storageLocation: String? = null,
    @SerialName("storage_date") val storageDate: String? = null,
    @SerialName("freshness_score") val freshnessScore: Double? = null,
    @SerialName("estimated_days_left") val estimatedDaysLeft: Int? = null
)

@Serializable
data class FoodResponse(
    val id: String,
    val name: String,
    @SerialName("storage_location") val storageLocation: String,
    @SerialName("storage_date") val storageDate: String,
    @SerialName("freshness_score") val freshnessScore: Double?,
    @SerialName("estimated_days_left") val estimatedDaysLeft: Int,
    @SerialName("expiry_date") val expiryDate: String,
    @SerialName("days_left") val daysLeft: Int,
    val status: FoodStatus,
    @SerialName("created_at") val createdAt: String,
    @SerialName("updated_at") val updatedAt: String
)

@Serializable
data class PaginationResponse(
    val page: Int,
    val limit: Int,
    @SerialName("total_items") val totalItems: Int,
    @SerialName("total_pages") val totalPages: Int,
)

@Serializable
data class FoodListResponse(
    val data: List<FoodResponse>,
    val pagination: PaginationResponse
)

@Serializable
data class UpdateFoodRequest(
    val name: String? = null,
    @SerialName("storage_location") val storageLocation: String? = null,
    @SerialName("estimated_days_left") val estimatedDaysLeft: Int? = null
)

@Serializable
data class StorageRecommendation(
    @SerialName("storage_location") val storageLocation: String,
    @SerialName("estimated_days_left") val estimatedDaysLeft: Int
)

@Serializable
data class PredictionResponse(
    @SerialName("detected_food") val detectedFood: String,
    val confidence: Double,
    @SerialName("freshness_score") val freshnessScore: Double,
    @SerialName("storage_recommendations") val storageRecommendations: List<StorageRecommendation>
)