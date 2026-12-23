package com.example.food_shelf_life_predictor.features.inventory.scan

import com.example.food_shelf_life_predictor.features.inventory.data.ApiException
import java.io.IOException
import java.net.SocketTimeoutException

enum class ScanErrorKind {
    UNREACHABLE,   // offline, ConnectException, 502, 503
    TIMEOUT,       // 504 atau timeout klien
    VALIDATION,    // 422
    FILE_INVALID,  // 413 atau 415
    UNKNOWN
}

data class ScanError(val kind: ScanErrorKind, val serverMessage: String? = null)

fun Throwable.toScanError(): ScanError = when (this) {
    is ApiException -> when (status) {
        413, 415 -> ScanError(ScanErrorKind.FILE_INVALID)
        422 -> ScanError(ScanErrorKind.VALIDATION, serverMessage)
        502, 503 -> ScanError(ScanErrorKind.UNREACHABLE)
        504 -> ScanError(ScanErrorKind.TIMEOUT)
        else -> ScanError(ScanErrorKind.UNKNOWN, serverMessage)
    }
    // Timeout harus dicek sebelum IOException karena turunannya IOException.
    is io.ktor.client.plugins.HttpRequestTimeoutException,
    is SocketTimeoutException -> ScanError(ScanErrorKind.TIMEOUT)
    is IOException -> ScanError(ScanErrorKind.UNREACHABLE)
    else -> ScanError(ScanErrorKind.UNKNOWN)
}
