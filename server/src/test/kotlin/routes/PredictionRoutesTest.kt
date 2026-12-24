package routes

import com.storeat.service.PredictionService
import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.network.sockets.ConnectTimeoutException
import io.ktor.client.network.sockets.SocketTimeoutException
import io.ktor.client.request.forms.formData
import io.ktor.client.request.forms.submitFormWithBinaryData
import io.ktor.client.statement.bodyAsText
import io.ktor.http.Headers
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import io.ktor.server.testing.ApplicationTestBuilder
import java.net.ConnectException
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

class PredictionRouteTest {

    private val jpegMagic = byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 0xFF.toByte())

    // Dummy "photo": JPEG signature followed by zeros.
    private fun jpeg(size: Int = 100) = ByteArray(size).also { jpegMagic.copyInto(it) }

    private fun prediction(
        food: String = "Tomato",
        recs: String = """{"storage_location":"freezer","estimated_days_left":30},
            {"storage_location":"chiller","estimated_days_left":7},
            {"storage_location":"pantry","estimated_days_left":3}"""
    ) = """{"detected_food":"$food","confidence":0.88,"freshness_score":0.85,
        "storage_recommendations":[$recs]}"""

    private val jsonHeaders = headersOf(HttpHeaders.ContentType, "application/json")

    private fun mlReplying(body: String, status: HttpStatusCode = HttpStatusCode.OK) =
        MockEngine { respond(body, status, jsonHeaders) }

    private suspend fun ApplicationTestBuilder.upload(
        bytes: ByteArray,
        field: String = "image"
    ): Pair<HttpStatusCode, JsonObject> {
        val response = client.submitFormWithBinaryData(
            url = "/api/v1/prediction/predict-image",
            formData = formData {
                append(field, bytes, Headers.build {
                    append(HttpHeaders.ContentType, "image/jpeg")
                    append(HttpHeaders.ContentDisposition, "filename=\"food.jpg\"")
                })
            }
        )
        return response.status to Json.parseToJsonElement(response.bodyAsText()).jsonObject
    }

    private fun JsonObject.errorCode() = this["error"]!!.jsonObject["code"]!!.jsonPrimitive.content

    private fun expectError(mlEngine: MockEngine, bytes: ByteArray, status: HttpStatusCode, code: String) =
        withApp(mlEngine) {
            val (actual, json) = upload(bytes)
            assertEquals(status, actual, "body was: $json")
            assertEquals(code, json.errorCode())
        }

    private fun expectBadGateway(mlBody: String) =
        expectError(mlReplying(mlBody), jpeg(), HttpStatusCode.BadGateway, "ML_SERVICE_BAD_RESPONSE")

    // --- happy path ---

    @Test
    fun `valid photo returns the prediction and calls the internal ML url`() {
        var mlPath: String? = null
        val engine = MockEngine { request ->
            mlPath = request.url.encodedPath
            respond(prediction(food = "tomato"), HttpStatusCode.OK, jsonHeaders)
        }
        withApp(engine) {
            val (code, json) = upload(jpeg())
            assertEquals(HttpStatusCode.OK, code, "body was: $json")
            assertEquals("Tomato", json["detected_food"]!!.jsonPrimitive.content)
            assertEquals(3, json["storage_recommendations"]!!.jsonArray.size)
            assertEquals("/internal/v1/predictions/predict-image", mlPath)
        }
    }

    // --- bad photo from Android ---

    @Test
    fun `wrong field name returns 400`() = withApp(mlReplying(prediction())) {
        val (code, json) = upload(jpeg(), field = "foto")
        assertEquals(HttpStatusCode.BadRequest, code, "body was: $json")
        assertEquals("INVALID_INPUT", json.errorCode())
    }

    @Test
    fun `empty file returns 400`() =
        expectError(mlReplying(prediction()), ByteArray(0), HttpStatusCode.BadRequest, "INVALID_INPUT")

    @Test
    fun `non image file returns 415`() =
        expectError(mlReplying(prediction()), "hello".toByteArray(), HttpStatusCode.UnsupportedMediaType, "INVALID_IMAGE_TYPE")

    @Test
    fun `file one byte over 5 MB returns 413`() =
        expectError(mlReplying(prediction()), jpeg(PredictionService.MAX_IMAGE_BYTES + 1), HttpStatusCode.PayloadTooLarge, "IMAGE_TOO_LARGE")

    @Test
    fun `file far over 5 MB returns 413`() =
        expectError(mlReplying(prediction()), jpeg(20 * 1024 * 1024), HttpStatusCode.PayloadTooLarge, "IMAGE_TOO_LARGE")

    // --- FastAPI problems ---

    @Test
    fun `ml service down returns 503`() =
        expectError(MockEngine { throw ConnectException("refused") }, jpeg(), HttpStatusCode.ServiceUnavailable, "ML_SERVICE_UNAVAILABLE")

    @Test
    fun `ml service timeout returns 504`() =
        expectError(MockEngine { throw SocketTimeoutException("slow") }, jpeg(), HttpStatusCode.GatewayTimeout, "ML_SERVICE_TIMEOUT")

    @Test
    fun `ml service connect timeout returns 504`() =
        expectError(MockEngine { throw ConnectTimeoutException("slow connect") }, jpeg(), HttpStatusCode.GatewayTimeout, "ML_SERVICE_TIMEOUT")

    @Test
    fun `ml 503 status returns 503`() =
        expectError(mlReplying("model missing", HttpStatusCode.ServiceUnavailable), jpeg(), HttpStatusCode.ServiceUnavailable, "ML_SERVICE_UNAVAILABLE")

    @Test
    fun `ml error status returns 502`() =
        expectError(mlReplying("oops", HttpStatusCode.InternalServerError), jpeg(), HttpStatusCode.BadGateway, "ML_SERVICE_BAD_RESPONSE")

    @Test
    fun `broken json returns 502`() = expectBadGateway("not json")

    @Test
    fun `missing one location returns 502`() = expectBadGateway(prediction(recs =
        """{"storage_location":"freezer","estimated_days_left":30},
           {"storage_location":"chiller","estimated_days_left":7}"""))

    @Test
    fun `duplicate location returns 502`() = expectBadGateway(prediction().replace("pantry", "chiller"))

    @Test
    fun `old room location returns 502`() = expectBadGateway(prediction().replace("pantry", "room"))

    @Test
    fun `negative days returns 502`() = expectBadGateway(prediction().replace("\"estimated_days_left\":3", "\"estimated_days_left\":-1"))

    @Test
    fun `food outside the 10 classes returns 502`() = expectBadGateway(prediction(food = "Egg"))
}