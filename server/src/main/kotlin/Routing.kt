package com.storeat

import com.storeat.routes.foodRoutes
import com.storeat.routes.healthRoutes
import com.storeat.service.FoodService
import com.storeat.routes.predictionRoutes
import com.storeat.service.PredictionService
import io.ktor.server.application.*
import io.ktor.server.routing.*

fun Application.configureRouting(foodService: FoodService, predictionService: PredictionService) {
    routing {
        healthRoutes()
        foodRoutes(foodService)
        predictionRoutes(predictionService)
    }
}