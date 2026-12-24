package routes

import io.ktor.client.request.get
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.HttpStatusCode
import io.ktor.http.contentType
import java.time.LocalDate
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

class SecurityTest {

    @BeforeTest
    fun setUp() = cleanFoods()

    private val injection = "x'; DROP TABLE foods; --"

    private fun foodBody(name: String) =
        """{"name":"$name","storage_location":"chiller","freshness_score":0.85,
            "storage_date":"${LocalDate.now()}","estimated_days_left":7}"""

    @Test
    fun `sql injection in a filter is rejected and the table survives`() = withApp {
        val response = client.get("/api/v1/foods?storage_location=chiller'%20OR%20'1'='1")
        assertEquals(HttpStatusCode.UnprocessableEntity, response.status)
        assertEquals(0, countFoods())
    }

    @Test
    fun `sql injection in a name is rejected and the table survives`() = withApp {
        val response = client.post("/api/v1/foods") {
            contentType(ContentType.Application.Json)
            setBody(foodBody(injection))
        }
        assertEquals(HttpStatusCode.UnprocessableEntity, response.status)
        assertEquals(0, countFoods())
    }

    @Test
    fun `sql injection in the id is rejected as bad input`() = withApp {
        val response = client.get("/api/v1/foods/1%20OR%201=1")
        assertEquals(HttpStatusCode.BadRequest, response.status)
    }

    @Test
    fun `client cannot set server-owned fields like id or expiry_date`() = withApp {
        val response = client.post("/api/v1/foods") {
            contentType(ContentType.Application.Json)
            setBody(
                """{"id":"00000000-0000-0000-0000-000000000001","expiry_date":"2099-01-01",
                    "name":"Tomato","storage_location":"chiller","freshness_score":0.85,
                    "storage_date":"${LocalDate.now()}","estimated_days_left":7}"""
            )
        }
        assertEquals(HttpStatusCode.BadRequest, response.status)
        assertEquals(0, countFoods())
    }

    @Test
    fun `page size is capped so one request cannot read the whole table`() = withApp {
        val response = client.get("/api/v1/foods?limit=1000000")
        assertEquals(HttpStatusCode.UnprocessableEntity, response.status)
    }

    @Test
    fun `error replies do not leak stack traces or class names`() = withApp {
        val response = client.post("/api/v1/foods") {
            contentType(ContentType.Application.Json)
            setBody("""{"name": """)
        }
        val body = response.bodyAsText()
        assertEquals(HttpStatusCode.BadRequest, response.status)
        assertFalse(body.contains("Exception") || body.contains("com.storeat") || body.contains("kotlinx"), body)
    }
}
