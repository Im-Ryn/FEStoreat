package com.example.food_shelf_life_predictor.features.inventory.scan

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.food_shelf_life_predictor.core.storage.ImageStorage
import com.example.food_shelf_life_predictor.features.inventory.FoodItem
import com.example.food_shelf_life_predictor.features.inventory.StorageLocation
import com.example.food_shelf_life_predictor.features.inventory.data.CreateFoodRequest
import com.example.food_shelf_life_predictor.features.inventory.data.FoodApi
import com.example.food_shelf_life_predictor.features.inventory.data.PredictionDto
import com.example.food_shelf_life_predictor.features.inventory.data.toFriendlyMessage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.io.File
import java.time.LocalDate

sealed interface ScanState {
    data object Idle : ScanState
    data class Loading(val photoPath: String) : ScanState

    data class Result(
        val photoPath: String,
        val prediction: PredictionDto,
        /** null = user wajib memilih dari 10 komoditas resmi. */
        val foodKey: String?,
        val location: StorageLocation,
        val manual: Boolean = false,
        val saving: Boolean = false,
        val errorMessage: String? = null
    ) : ScanState {
        /** Gerbang 1: bahan busuk. Simpan selalu terkunci. */
        val spoiled: Boolean get() = !manual && prediction.freshnessScore < FRESHNESS_THRESHOLD
        /** Gerbang 2: AI kurang yakin, atau user masuk lewat mode manual. */
        val unsure: Boolean get() = manual || prediction.confidence < CONFIDENCE_THRESHOLD
        val canSave: Boolean get() = !spoiled && foodKey != null && !saving
    }

    /** Foto tetap disimpan supaya "Coba Lagi" bisa mengirim ulang. */
    data class Error(val error: ScanError, val photoPath: String) : ScanState
}

class ScanViewModel : ViewModel() {
    private val api = FoodApi()
    private val _state = MutableStateFlow<ScanState>(ScanState.Idle)
    val state: StateFlow<ScanState> = _state.asStateFlow()
    private var job: Job? = null

    fun analyze(photoPath: String) {
        _state.value = ScanState.Loading(photoPath)
        job = viewModelScope.launch {
            try {
                val prediction = api.predictImage(File(photoPath))
                val spoiled = prediction.freshnessScore < FRESHNESS_THRESHOLD
                val confident = prediction.confidence >= CONFIDENCE_THRESHOLD
                val known = foodClassFor(prediction.detectedFood) != null
                _state.value = ScanState.Result(
                    photoPath = photoPath,
                    prediction = prediction,
                    foodKey = prediction.detectedFood.takeIf { known && (confident || spoiled) },
                    location = StorageLocation.CHILLER
                )
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                android.util.Log.e("ScanViewModel", "Scan gagal", e)
                // State berubah dari Loading, jadi dialog loading pasti tertutup.
                _state.value = ScanState.Error(e.toScanError(), photoPath)
            }
        }
    }

    fun retry() {
        (_state.value as? ScanState.Error)?.let { analyze(it.photoPath) }
    }

    /** Dari dialog error: lanjut tanpa AI, user memilih komoditas sendiri. */
    fun chooseManual() {
        val s = _state.value as? ScanState.Error ?: return
        _state.value = ScanState.Result(
            photoPath = s.photoPath,
            prediction = manualPrediction(null),
            foodKey = null,
            location = StorageLocation.CHILLER,
            manual = true
        )
    }

    fun selectFood(key: String) {
        val fc = foodClassFor(key) ?: return   // tolak komoditas di luar 10 kelas
        updateResult { s ->
            if (s.manual) s.copy(foodKey = key, prediction = manualPrediction(key), location = fc.recommended)
            else s.copy(foodKey = key)
        }
    }

    fun selectLocation(location: StorageLocation) = updateResult { it.copy(location = location) }

    private fun updateResult(block: (ScanState.Result) -> ScanState.Result) {
        (_state.value as? ScanState.Result)?.let { _state.value = block(it) }
    }

    fun save(onSaved: (FoodItem) -> Unit) {
        val s = _state.value as? ScanState.Result ?: return
        val key = s.foodKey ?: return
        if (!s.canSave) return
        val days = s.prediction.storageRecommendations
            .firstOrNull { StorageLocation.fromApi(it.storageLocation) == s.location }
            ?.estimatedDaysLeft ?: return

        _state.value = s.copy(saving = true, errorMessage = null)
        viewModelScope.launch {
            try {
                val dto = api.createFood(
                    CreateFoodRequest(
                        name = key,
                        storageLocation = s.location.apiValue,
                        storageDate = LocalDate.now().toString(),
                        freshnessScore = if (s.manual) null else s.prediction.freshnessScore,
                        estimatedDaysLeft = days
                    )
                )
                onSaved(dto.toFoodItem().copy(photoPath = s.photoPath))
                _state.value = ScanState.Idle
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _state.value = s.copy(saving = false, errorMessage = e.toFriendlyMessage())
            }
        }
    }

    /** Dipakai untuk batal, tutup dialog error, dan foto ulang. Menghapus foto sementara. */
    fun cancel() {
        job?.cancel()
        val path = when (val s = _state.value) {
            is ScanState.Loading -> s.photoPath
            is ScanState.Result -> s.photoPath
            is ScanState.Error -> s.photoPath
            else -> null
        }
        path?.let { viewModelScope.launch(Dispatchers.IO) { ImageStorage.delete(it) } }
        _state.value = ScanState.Idle
    }
}
