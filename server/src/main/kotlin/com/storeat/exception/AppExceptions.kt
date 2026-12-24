package com.storeat.exception

import io.ktor.http.HttpStatusCode

open class AppException(
    val status: HttpStatusCode,
    val code: String,
    message: String
): RuntimeException(message)

class InvalidInputException(message: String):
        AppException(HttpStatusCode.BadRequest, "INVALID_INPUT",message)

class ValidationException(message: String):
        AppException(HttpStatusCode.UnprocessableEntity, "VALIDATION_ERROR",message)

class NotFoundException(message: String = "Makanan tidak ditemukan"):
        AppException(HttpStatusCode.NotFound, "FOOD_NOT_FOUND",message)

class ImageTooLargeException(message: String = "Ukuran gambar maksimal 5mb"):
        AppException(HttpStatusCode.PayloadTooLarge, "IMAGE_TOO_LARGE",message)

class InvalidImageTypeException(message: String="Format gambar harus JPG, JPEG, atau PNG"):
        AppException(HttpStatusCode.UnsupportedMediaType, "INVALID_IMAGE_TYPE",message)

class MlServiceBadResponseException(message: String="Layanan ML mengirim respons yang tidak valid"):
        AppException(HttpStatusCode.BadGateway, "ML_SERVICE_BAD_RESPONSE",message)

class MlServiceUnavailableException(message: String="Layanan ML tidak dapat dihubungi"):
        AppException(HttpStatusCode.ServiceUnavailable, "ML_SERVICE_UNAVAILABLE",message)

class MlServiceTimeoutException(message: String="Layanan ML tidak merespons tepat waktu"):
        AppException(HttpStatusCode.GatewayTimeout, "ML_SERVICE_TIMEOUT",message)

class UnauthorizedException(message: String = "Token tidak valid atau sudah kedaluwarsa"):
        AppException(HttpStatusCode.Unauthorized, "UNAUTHORIZED", message)

class InvalidCredentialsException(message: String = "Email atau kata sandi salah"):
        AppException(HttpStatusCode.Unauthorized, "INVALID_CREDENTIALS", message)

class EmailAlreadyExistsException(message: String = "Email sudah terdaftar"):
        AppException(HttpStatusCode.Conflict, "EMAIL_ALREADY_EXISTS", message)