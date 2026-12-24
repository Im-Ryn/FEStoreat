package com.storeat

import com.storeat.exception.AppException
import com.storeat.model.ErrorBody
import com.storeat.model.ErrorResponse
import io.ktor.http.*
import io.ktor.server.application.*
import io.ktor.server.plugins.BadRequestException
import io.ktor.server.plugins.ContentTransformationException
import io.ktor.server.plugins.statuspages.*
import io.ktor.server.response.*
import java.sql.SQLException
import java.sql.SQLTransientConnectionException

fun Application.configureStatusPages() {
    install(StatusPages) {
        exception<AppException> { call, cause ->
            call.respond(
                cause.status,
                ErrorResponse(ErrorBody(cause.code, cause.message ?: "Terjadi kesalahan pada permintaan"))
            )
        }

        exception<ContentTransformationException> { call, _ ->
            call.respond(
                HttpStatusCode.BadRequest,
                ErrorResponse(ErrorBody("INVALID_INPUT", "Format body request tidak valid"))
            )
        }

        exception<BadRequestException> { call, _ ->
            call.respond(
                HttpStatusCode.BadRequest,
                ErrorResponse(ErrorBody("INVALID_INPUT", "Format body request tidak valid"))
            )
        }

        exception<SQLException> { call, cause ->
            call.application.log.error("Database error", cause)
            // Hikari throws SQLTransientConnectionException when no connection is available; SQLState "08xx" = connection failure.
            val dbDown = cause is SQLTransientConnectionException || cause.sqlState?.startsWith("08") == true
            if (dbDown) {
                call.respond(
                    HttpStatusCode.ServiceUnavailable,
                    ErrorResponse(ErrorBody("DATABASE_UNAVAILABLE", "Database sedang tidak tersedia"))
                )
            } else {
                call.respond(
                    HttpStatusCode.InternalServerError,
                    ErrorResponse(ErrorBody("INTERNAL_SERVER_ERROR", "Ada masalah dengan server"))
                )
            }
        }

        exception<Throwable> { call, cause ->
            call.application.log.error("Unhandled error", cause)
            call.respond(
                HttpStatusCode.InternalServerError,
                ErrorResponse(ErrorBody("INTERNAL_SERVER_ERROR", "Ada masalah dengan server"))
            )
        }
    }
}
