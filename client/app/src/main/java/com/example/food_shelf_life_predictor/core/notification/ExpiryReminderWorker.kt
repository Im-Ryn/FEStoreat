package com.example.food_shelf_life_predictor.core.notification

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.example.food_shelf_life_predictor.core.network.ApiConfig
import com.example.food_shelf_life_predictor.features.inventory.FoodStatus
import com.example.food_shelf_life_predictor.features.inventory.data.FoodApi
import com.example.food_shelf_life_predictor.features.inventory.mockFoods
import kotlin.coroutines.cancellation.CancellationException

class ExpiryReminderWorker(
    context: Context,
    params: WorkerParameters
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val foods = try {
            if (ApiConfig.USE_MOCK) mockFoods
            else FoodApi().getFoods().map { it.toFoodItem() }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return if (runAttemptCount < 3) Result.retry() else Result.success()
        }

        val needAttention = foods.filter { it.status != FoodStatus.FRESH }
        NotificationHelper.showExpiryReminder(applicationContext, needAttention)
        return Result.success()
    }
}
