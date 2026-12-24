package com.storeat

import com.storeat.config.configureDatabase
import com.storeat.repository.JdbcFoodRepository
import com.storeat.service.FoodService
import com.storeat.service.ShelfLifeService
import com.storeat.client.MlClient
import com.storeat.service.PredictionService
import io.ktor.client.engine.HttpClientEngine
import io.ktor.client.engine.cio.CIO
import io.ktor.server.application.*
import io.ktor.server.plugins.calllogging.*

fun Application.module(mlEngine: HttpClientEngine = CIO.create()) {
    install(CallLogging)
    configureSerialization()
    configureStatusPages()

    val dataSource = configureDatabase()
    val shelfLifeService = ShelfLifeService()
    val foodRepository = JdbcFoodRepository(dataSource)
    val foodService = FoodService(foodRepository, shelfLifeService)

    val mlClient = MlClient(mlEngine, System.getenv("ML_SERVICE_URL")
        ?: "http://localhost:8000")

    monitor.subscribe(ApplicationStopped) {
        mlClient.close()
        mlEngine.close()
    }

    val predictionService = PredictionService(mlClient)

    configureRouting(foodService, predictionService)
}
