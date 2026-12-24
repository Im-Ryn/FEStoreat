package com.storeat.client

import com.storeat.exception.MlServiceBadResponseException
import com.storeat.exception.MlServiceTimeoutException
import com.storeat.exception.MlServiceUnavailableException
import com.storeat.model.PredictionResponse
import io.ktor.client.HttpClient
import io.ktor.client.engine.HttpClientEngine
import io.ktor.client.network.sockets.ConnectTimeoutException
import io.ktor.client.network.sockets.SocketTimeoutException
import io.ktor.client.plugins.HttpRequestTimeoutException
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.request.forms.formData
import io.ktor.client.request.forms.submitFormWithBinaryData
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.Headers
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.isSuccess
import java.io.IOException
import java.nio.channels.UnresolvedAddressException
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

class MlClient(engine: HttpClientEngine, private val baseUrl: String) {

    private val http = HttpClient(engine) {
        // Contract 2.6: 5 s to connect, 30 s for the whole prediction.
        install(HttpTimeout) {
            connectTimeoutMillis = 5_000
            requestTimeoutMillis = 30_000
        }
    }

    private val json = Json { ignoreUnknownKeys = true }

    suspend fun predict(image: ByteArray, contentType: ContentType): PredictionResponse {
        val (status, text) = try {
            val response = http.submitFormWithBinaryData(
                url = "${baseUrl.trimEnd('/')}/internal/v1/predictions/predict-image",
                formData = formData {
                    append("image",image, Headers.build {
                        append(HttpHeaders.ContentType, contentType.toString())
                        append(HttpHeaders.ContentDisposition, "filename=\"image.${contentType.contentSubtype}\"")
                    })
                }
            )
            response.status to response.bodyAsText()
        }catch (e: HttpRequestTimeoutException){
            throw MlServiceTimeoutException()
        }catch (e: ConnectTimeoutException){
            throw MlServiceTimeoutException()
        }catch (e: SocketTimeoutException){
            throw MlServiceTimeoutException()
        }catch (e: IOException){
            throw MlServiceUnavailableException()
        }catch (e: UnresolvedAddressException){
            throw MlServiceUnavailableException()
        }
        if (status == HttpStatusCode.ServiceUnavailable) {
            throw MlServiceUnavailableException()
        }
        if(!status.isSuccess()) {
            throw MlServiceBadResponseException("Layanan ML membalas status ${status.value}")
        }

        return try{
            json.decodeFromString<PredictionResponse>(text)
        }catch (e: SerializationException){
            throw MlServiceBadResponseException()
        }
    }

    fun close() = http.close()
}