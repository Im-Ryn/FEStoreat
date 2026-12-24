package com.storeat.routes

import com.storeat.service.PredictionService
import io.ktor.http.content.PartData
import io.ktor.http.content.forEachPart
import io.ktor.server.request.receiveMultipart
import io.ktor.server.response.respond
import io.ktor.server.routing.Route
import io.ktor.server.routing.post
import io.ktor.utils.io.readRemaining
import kotlinx.io.readByteArray
import com.storeat.exception.ImageTooLargeException
import io.ktor.server.request.contentLength

fun Route.predictionRoutes(predictionService: PredictionService){
    post("/api/v1/prediction/predict-image") {
        val size = call.request.contentLength()
        if(size != null && size > PredictionService.MAX_IMAGE_BYTES + 64*1024) throw ImageTooLargeException()
        var image: ByteArray? = null

        call.receiveMultipart(formFieldLimit = PredictionService.MAX_IMAGE_BYTES + 1L).forEachPart { part ->
            if (part is PartData.FileItem && part.name == "image"){
                image = part.provider().readRemaining().readByteArray()
            }

            part.dispose()
        }

        call.respond(predictionService.predict(image))
    }
}