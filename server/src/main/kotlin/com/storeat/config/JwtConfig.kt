package com.storeat.config

import com.auth0.jwt.JWT
import com.auth0.jwt.JWTVerifier
import com.auth0.jwt.algorithms.Algorithm
import com.storeat.model.ErrorBody
import com.storeat.model.ErrorResponse
import io.ktor.http.HttpStatusCode
import io.ktor.server.application.Application
import io.ktor.server.application.install
import io.ktor.server.auth.Authentication
import io.ktor.server.auth.jwt.JWTPrincipal
import io.ktor.server.auth.jwt.jwt
import io.ktor.server.response.respond
import java.time.Instant
import java.util.Date
import java.util.UUID

class JwtConfig(
    secret: String,
    val issuer: String = DEFAULT_ISSUER,
    val expiresInSeconds: Long = DEFAULT_EXPIRES_IN_SECONDS
) {
    init {
        if (secret.isBlank()) error("Environment variable JWT_SECRET belum di set")
    }

    private val algorithm: Algorithm = Algorithm.HMAC256(secret)

    val verifier: JWTVerifier = JWT
        .require(algorithm)
        .withIssuer(issuer)
        .build()

    fun generateToken(userId: UUID, now: Instant = Instant.now()): String =
        JWT.create()
            .withIssuer(issuer)
            .withSubject(userId.toString())
            .withIssuedAt(Date.from(now))
            .withExpiresAt(Date.from(now.plusSeconds(expiresInSeconds)))
            .sign(algorithm)

    companion object {
        const val AUTH_NAME = "auth-jwt"
        const val DEFAULT_ISSUER = "storeat-server"
        const val DEFAULT_EXPIRES_IN_SECONDS = 7L * 24 * 60 * 60

        fun fromEnv(secret: String? = System.getenv("JWT_SECRET")): JwtConfig {
            if (secret.isNullOrBlank()) error("Environment variable JWT_SECRET belum di set")
            return JwtConfig(secret)
        }
    }
}

fun Application.configureAuthentication(jwtConfig: JwtConfig) {
    install(Authentication) {
        jwt(JwtConfig.AUTH_NAME) {
            verifier(jwtConfig.verifier)
            validate { credential ->
                val subject = credential.payload.subject ?: return@validate null
                try {
                    UUID.fromString(subject)
                    JWTPrincipal(credential.payload)
                } catch (_: IllegalArgumentException) {
                    null
                }
            }
            challenge { _, _ ->
                call.respond(
                    HttpStatusCode.Unauthorized,
                    ErrorResponse(ErrorBody("UNAUTHORIZED", "Token tidak valid atau sudah kedaluwarsa"))
                )
            }
        }
    }
}
