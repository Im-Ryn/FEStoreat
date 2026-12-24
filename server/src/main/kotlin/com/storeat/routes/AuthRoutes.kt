package com.storeat.routes

import com.storeat.config.JwtConfig
import com.storeat.exception.UnauthorizedException
import com.storeat.model.LoginRequest
import com.storeat.model.RegisterRequest
import com.storeat.service.AuthService
import io.ktor.http.HttpStatusCode
import io.ktor.server.auth.authenticate
import io.ktor.server.auth.jwt.JWTPrincipal
import io.ktor.server.auth.principal
import io.ktor.server.request.receive
import io.ktor.server.response.respond
import io.ktor.server.routing.Route
import io.ktor.server.routing.get
import io.ktor.server.routing.post
import io.ktor.server.routing.route
import java.util.UUID

fun Route.authRoutes(authService: AuthService) {
    route("/api/v1/auth") {
        post("/register") {
            val request = call.receive<RegisterRequest>()
            val response = authService.register(request)
            call.respond(HttpStatusCode.Created, response)
        }

        post("/login") {
            val request = call.receive<LoginRequest>()
            val response = authService.login(request)
            call.respond(HttpStatusCode.OK, response)
        }

        authenticate(JwtConfig.AUTH_NAME) {
            get("/me") {
                val userId = call.principal<JWTPrincipal>()?.subject?.let(UUID::fromString)
                    ?: throw UnauthorizedException()
                call.respond(HttpStatusCode.OK, authService.getProfile(userId))
            }
        }
    }
}
