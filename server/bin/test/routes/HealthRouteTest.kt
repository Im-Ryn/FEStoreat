package routes

import com.storeat.module
import io.ktor.client.request.get
import io.ktor.client.statement.bodyAsText
import io.ktor.http.HttpStatusCode
import io.ktor.server.testing.testApplication
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class HealthRouteTest {

    @Test
    fun `health returns ok`() = testApplication {
        application { module() }

        val response = client.get("/health")
        val body = response.bodyAsText()

        assertEquals(HttpStatusCode.OK, response.status, "body was: $body")
        assertTrue(body.contains("\"status\":\"ok\""), "body was: $body")
        assertTrue(body.contains("\"service\":\"food-management-backend\""), "body was: $body")
    }
}