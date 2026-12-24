package com.storeat.service

import com.storeat.client.MlClient
import com.storeat.exception.ImageTooLargeException
import com.storeat.exception.InvalidImageTypeException
import com.storeat.exception.InvalidInputException
import com.storeat.exception.MlServiceBadResponseException
import com.storeat.model.FoodCatalog
import com.storeat.model.PredictionResponse
import com.storeat.model.StorageZone
import io.ktor.http.ContentType

class PredictionService (private val mlClient: MlClient) {

    suspend fun predict(image: ByteArray?): PredictionResponse {
        if (image == null || image.isEmpty()) throw InvalidInputException("Field image wajib berisi file gambar")
        if (image.size > MAX_IMAGE_BYTES) throw ImageTooLargeException()
        val type = detectImageType(image) ?: throw InvalidImageTypeException()

        return validate(mlClient.predict(image,type))
    }

    // The client's Content-Type header can lie, so read the file's first bytes instead.
    private fun detectImageType(bytes: ByteArray): ContentType? = when {
        bytes.startsWith(JPEG_MAGIC) -> ContentType.Image.JPEG
        bytes.startsWith(PNG_MAGIC) -> ContentType.Image.PNG
        else -> null
    }

    private fun ByteArray.startsWith(prefix: ByteArray): Boolean = size >= prefix.size && prefix.indices.all {this[it] == prefix[it]}

    private fun validate(prediction: PredictionResponse): PredictionResponse {
        val food = FoodCatalog.canonical(prediction.detectedFood)
            ?: throw MlServiceBadResponseException("detected_food bukan salah satu dari 10 kelas")

        if(prediction.confidence !in 0.0..1.0 || prediction.freshnessScore !in 0.0..1.0){
            throw MlServiceBadResponseException("confidence dan freshness_score harus di antara 0 dan 1")
        }

        val zones = prediction.storageRecommendations.map{
            StorageZone.fromValue(it.storageLocation)
                ?: throw MlServiceBadResponseException("storage_location tidak dikenali")
        }

        if (zones.size != StorageZone.entries.size || zones.toSet().size != zones.size){
            throw MlServiceBadResponseException("storage_recommendations harus berisi freezer, chiller, dan pantry masing-masing satu kali")
        }

        if (prediction.storageRecommendations.any {it.estimatedDaysLeft !in 0..ShelfLifeService.MAX_ESTIMATED_DAYS }) {
            throw MlServiceBadResponseException("estimated_days_left di luar rentang yang diizinkan")
        }

        return prediction.copy(detectedFood = food)
    }

    companion object {
        // Contract 7.1: images up to 5 MB.
        const val MAX_IMAGE_BYTES = 5 * 1024 * 1024
        private val JPEG_MAGIC = byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 0xFF.toByte())
        private val PNG_MAGIC = byteArrayOf(0x89.toByte(), 0x50, 0x4E, 0x47)
    }
}