package com.storeat.routes

import com.storeat.exception.InvalidInputException
import com.storeat.model.CreateFoodRequest
import com.storeat.model.UpdateFoodRequest
import com.storeat.service.FoodService
import io.ktor.http.HttpStatusCode
import io.ktor.server.request.receive
import io.ktor.server.response.respond
import io.ktor.server.routing.Route
import io.ktor.server.routing.delete
import io.ktor.server.routing.get
import io.ktor.server.routing.patch
import io.ktor.server.routing.post
import io.ktor.server.routing.route

fun Route.foodRoutes(foodService: FoodService) {
    route("/api/v1/foods") {
        post {
            val request = call.receive<CreateFoodRequest>()
            val response = foodService.addFood(request)
            call.respond(HttpStatusCode.Created, response)
        }

        get {
            val params = call.request.queryParameters
            call.respond(
                foodService.listFoods(
                    params["status"],
                    params["storage_location"],
                    params["page"],
                    params["limit"]
                )
            )
        }

        get("/{id}"){
            val id = call.parameters["id"] ?: throw InvalidInputException("id wajib diisi")
            call.respond(foodService.getFood(id))
        }

        patch("/{id}"){
            val id = call.parameters["id"]?: throw InvalidInputException("id wajib diisi")
            val request = call.receive<UpdateFoodRequest>()
            call.respond(foodService.updateFood(id, request))
        }

        delete("/{id}") {
            val id = call.parameters["id"] ?: throw InvalidInputException("id wajib diisi")
            foodService.deleteFood(id)
            call.respond(HttpStatusCode.NoContent)
        }

    }
}