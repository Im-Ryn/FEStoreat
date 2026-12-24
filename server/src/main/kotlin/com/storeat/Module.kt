package com.storeat

import com.storeat.client.MlClient
import com.storeat.config.JwtConfig
import com.storeat.config.configureAuthentication
import com.storeat.config.configureDatabase
import com.storeat.repository.JdbcFoodRepository
import com.storeat.repository.JdbcUserRepository
import com.storeat.service.AuthService
import com.storeat.service.FoodService
import com.storeat.service.PredictionService
import com.storeat.service.ShelfLifeService
import io.ktor.client.engine.HttpClientEngine
import io.ktor.client.engine.cio.CIO
import io.ktor.server.application.*
import io.ktor.server.plugins.calllogging.*

fun Application.module(mlEngine: HttpClientEngine = CIO.create()) {
    install(CallLogging)
    configureSerialization()
    configureStatusPages()

    val jwtConfig = JwtConfig.fromEnv()
    configureAuthentication(jwtConfig)

    val dataSource = configureDatabase()
    val shelfLifeService = ShelfLifeService()
    val foodRepository = JdbcFoodRepository(dataSource)
    val foodService = FoodService(foodRepository, shelfLifeService)
    val userRepository = JdbcUserRepository(dataSource)
    val authService = AuthService(userRepository, jwtConfig)

    val mlClient = MlClient(mlEngine, System.getenv("ML_SERVICE_URL")
        ?: "http://localhost:8000")

    monitor.subscribe(ApplicationStopped) {
        mlClient.close()
        mlEngine.close()
    }

    val predictionService = PredictionService(mlClient)

    configureRouting(foodService, predictionService, authService)
}
