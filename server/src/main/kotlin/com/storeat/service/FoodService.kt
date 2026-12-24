package com.storeat.service

import com.storeat.exception.InvalidInputException
import com.storeat.exception.ValidationException
import com.storeat.model.CreateFoodRequest
import com.storeat.model.Food
import com.storeat.model.FoodCatalog
import com.storeat.model.FoodResponse
import com.storeat.model.StorageZone
import com.storeat.repository.FoodRepository
import com.storeat.exception.NotFoundException
import com.storeat.model.FoodListResponse
import com.storeat.model.FoodQuery
import com.storeat.model.PaginationResponse
import com.storeat.model.UpdateFoodRequest
import java.math.BigDecimal
import java.math.RoundingMode
import java.time.Instant
import java.time.LocalDate
import java.time.format.DateTimeParseException
import java.util.UUID

class FoodService(
    private val repository: FoodRepository,
    private val shelfLife: ShelfLifeService
){
    fun addFood(request: CreateFoodRequest): FoodResponse{
        val rawName = request.name?.trim()
        if (rawName.isNullOrEmpty()) throw ValidationException("Harus ada input nama")
        if (rawName.length > MAX_NAME_LENGTH) {
            throw ValidationException("name maksimal $MAX_NAME_LENGTH karakter")
        }

        val rawLocation = request.storageLocation
            ?: throw ValidationException("storage_location dibutuhkan")
        val location = StorageZone.fromValue(rawLocation)
            ?: throw ValidationException("storage_location harus salah satu dari: freezer, chiller, pantry")

        val rawDate = request.storageDate
            ?: throw ValidationException("storage_date dibutuhkan")
        val storageDate = try {
            LocalDate.parse(rawDate)
        } catch (e: DateTimeParseException) {
            throw ValidationException("storage_date harus menggunakan format YYYY-MM-DD")
        }

        val score = request.freshnessScore?.let { rawScore ->
            if (rawScore !in 0.0..1.0){
                throw ValidationException("freshness_score harus diantara 0 dan 1")
            }
            if (rawScore < ShelfLifeService.MIN_FRESHNESS_SCORE){
                throw ValidationException(
                    "Makanan sudah tidak layak simpan (freshness_score di bawah ${ShelfLifeService.MIN_FRESHNESS_SCORE})"
                )
            }
            // The column is DECIMAL(4,3); round here so the POST reply matches what GET reads back.
            BigDecimal.valueOf(rawScore).setScale(3, RoundingMode.HALF_UP).toDouble()
        }

        // PO #1: packaged foods (freshness_score == null) allow free names; AI fresh foods must use the 10 official classes.
        val name = if (score == null) {
            rawName
        } else {
            FoodCatalog.canonical(rawName) ?: listFoodName()
        }

        val estimatedDays = request.estimatedDaysLeft?: throw ValidationException("estimated_days_left wajib diisi")
        if (estimatedDays < 0) throw ValidationException("estimated_days_left tidak boleh negatif")
        if (estimatedDays > ShelfLifeService.MAX_ESTIMATED_DAYS) {
            throw ValidationException("estimated_days_left maksimal ${ShelfLifeService.MAX_ESTIMATED_DAYS}")
        }

        val now = Instant.now()

        val food = Food(
            id = UUID.randomUUID(),
            name = name,
            storageLocation = location,
            storageDate = storageDate,
            freshnessScore = score,
            estimatedDaysLeft = estimatedDays,
            expiryDate = shelfLife.calculateExpiryDate(storageDate,estimatedDays),
            createdAt = now,
            updatedAt = now
        )

        return repository.insert(food).toResponse(shelfLife)
    }

    fun getFood(rawId: String): FoodResponse{
        val id = parseId(rawId)
        val food = repository.findById(id)?: throw NotFoundException()
        return food.toResponse(shelfLife)
    }

    private fun parseId(rawId: String): UUID{
        if(rawId.length != 36) throw InvalidInputException("id harus valid UUID")
        return try{
            UUID.fromString(rawId)
        } catch (e: IllegalArgumentException){
            throw InvalidInputException("id harus valid UUID")
        }
    }

    fun listFoods(
        rawStatus: String?,
        rawLocation: String?,
        rawPage: String?,
        rawLimit: String?
    ): FoodListResponse{
        val page = parsePositive(rawPage, "page", default = 1)
        val limit = parsePositive(rawLimit, "limit", default = 20)
        if(limit > 100) throw ValidationException("limit maksimal 100")

        val location = rawLocation?.let{
            StorageZone.fromValue(it)
                ?: throw ValidationException("storage_location harus salah satu dari: freezer, chiller, pantry")
        }

        val today = shelfLife.today()
        var expiryFrom: LocalDate? = null
        var expiryTo: LocalDate? = null

        when (rawStatus) {
            null -> {}
            "fresh" -> expiryFrom = today.plusDays(ShelfLifeService.EXPIRING_SOON_DAYS + 1L)
            "expiring_soon" -> {
                expiryFrom = today.plusDays(ShelfLifeService.CRITICAL_DAYS + 1L)
                expiryTo = today.plusDays(ShelfLifeService.EXPIRING_SOON_DAYS.toLong())
            }
            "critical" -> {
                expiryFrom = today.plusDays(1)
                expiryTo = today.plusDays(ShelfLifeService.CRITICAL_DAYS.toLong())
            }
            "expired" -> expiryTo = today
            else -> throw ValidationException("Status harus diantara fresh, expiring_soon, critical, expired")
        }

        val result = repository.findAll(
            FoodQuery(location, expiryFrom, expiryTo, limit, offset = (page - 1).toLong()*limit)
        )
        val totalPages = ((result.totalItems + limit - 1) / limit).toInt()

        return FoodListResponse(
            data = result.items.map {it.toResponse(shelfLife)},
            pagination = PaginationResponse(page, limit, result.totalItems.toInt(), totalPages)
        )
    }

    fun updateFood(rawId: String, request: UpdateFoodRequest): FoodResponse{
        val id = parseId(rawId)

        val trimmedName = request.name?.let { raw ->
            val trimmed = raw.trim()
            if (trimmed.isEmpty()) throw ValidationException("name tidak boleh kosong")
            if (trimmed.length > MAX_NAME_LENGTH) {
                throw ValidationException("name maksimal $MAX_NAME_LENGTH karakter")
            }
            trimmed
        }

        val newLocation = request.storageLocation?.let{
            StorageZone.fromValue(it)
                ?: throw ValidationException("storage_location harus salah satu dari: freezer, chiller, pantry")
        }

        val newDays = request.estimatedDaysLeft
        if (newDays != null && newDays < 0) throw ValidationException("estimated_days_left tidak boleh negatif")
        if (newDays != null && newDays > ShelfLifeService.MAX_ESTIMATED_DAYS) {
            throw ValidationException("estimated_days_left maksimal ${ShelfLifeService.MAX_ESTIMATED_DAYS}")
        }

        if (trimmedName == null && newLocation == null && newDays == null){
            throw ValidationException("Kirim minimal satu field: name, storage_location, atau estimated_days_left")
        }

        val current = repository.findById(id)?: throw NotFoundException()

        val newName = trimmedName?.let { name ->
            if (current.freshnessScore == null) {
                name
            } else {
                FoodCatalog.canonical(name) ?: listFoodName()
            }
        }

        // Contract 3.6: an estimate belongs to one location, so a new location needs its own estimate.
        if (newLocation != null && newLocation != current.storageLocation && newDays == null) {
            throw ValidationException("estimated_days_left wajib dikirim saat storage_location diubah")
        }

        val days = newDays ?: current.estimatedDaysLeft
        val updated = current.copy(
            name = newName ?: current.name,
            storageLocation = newLocation ?: current.storageLocation,
            estimatedDaysLeft = days,
            expiryDate = shelfLife.calculateExpiryDate(current.storageDate, days),
            updatedAt = Instant.now()
        )

        if (!repository.update(updated)) throw NotFoundException()
        return updated.toResponse(shelfLife)
    }

    fun deleteFood(rawId: String) {
        val id = parseId(rawId)
        if (!repository.delete(id)) throw NotFoundException()
    }

    private fun parsePositive(raw: String?, name:String, default: Int): Int{
        if (raw == null) return default
        val value = raw.toIntOrNull() ?: throw ValidationException("$name harus berupa angka")
        if (value < 1) throw ValidationException("$name minimal 1")
        return value
    }

    private fun listFoodName(): Nothing {
        throw ValidationException("name harus salah satu dari: ${FoodCatalog.NAMES.joinToString(", ")}")
    }

    companion object {
        const val MAX_NAME_LENGTH = 100
    }
}