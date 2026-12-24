package routes

import io.ktor.client.request.get
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.HttpStatusCode
import io.ktor.http.contentType
import io.ktor.server.testing.ApplicationTestBuilder
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.test.AfterTest

class FoodPostTest {

    @BeforeTest
    fun setUp() = cleanFoods()

    private fun foodJson(
        name: String? = "Tomato",
        location: String? = "chiller",
        date: String? = todayJakarta().toString(),
        score: String? = "0.85",
        days: String? = "7"
    ): String {
        val fields = mutableListOf<String>()
        name?.let { fields += "\"name\":\"$it\"" }
        location?.let { fields += "\"storage_location\":\"$it\"" }
        date?.let { fields += "\"storage_date\":\"$it\"" }
        score?.let { fields += "\"freshness_score\":$it" }
        days?.let { fields += "\"estimated_days_left\":$it" }
        return "{" + fields.joinToString(",") + "}"
    }

    private suspend fun ApplicationTestBuilder.expectValidationError(requestBody: String) {
        val response = client.post("/api/v1/foods") {
            contentType(ContentType.Application.Json)
            setBody(requestBody)
        }
        val body = response.bodyAsText()
        assertEquals(HttpStatusCode.UnprocessableEntity, response.status, "body was: $body")

        val error = Json.parseToJsonElement(body).jsonObject["error"]!!.jsonObject
        assertEquals("VALIDATION_ERROR", error["code"]!!.jsonPrimitive.content)
        assertEquals(0, countFoods())
    }

    @Test
    fun `valid request creates food and returns 201`() = withApp {
        val today = todayJakarta()
        val response = client.post("/api/v1/foods") {
            contentType(ContentType.Application.Json)
            setBody(
                """{"name":"Tomato","storage_location":"chiller","storage_date":"$today",
                    "freshness_score":0.85,"estimated_days_left":7}"""
            )
        }
        val body = response.bodyAsText()
        assertEquals(HttpStatusCode.Created, response.status, "body was: $body")

        val json = Json.parseToJsonElement(body).jsonObject
        assertEquals("Tomato", json["name"]!!.jsonPrimitive.content)
        assertEquals("chiller", json["storage_location"]!!.jsonPrimitive.content)
        assertEquals(today.plusDays(7).toString(), json["expiry_date"]!!.jsonPrimitive.content)
        assertEquals("7", json["days_left"]!!.jsonPrimitive.content)
        assertEquals("fresh", json["status"]!!.jsonPrimitive.content)
        assertEquals(1, countFoods())
    }

    @Test
    fun `missing name returns 422 and saves nothing`() = withApp {
        val response = client.post("/api/v1/foods") {
            contentType(ContentType.Application.Json)
            setBody(
                """{"storage_location":"chiller","storage_date":"${todayJakarta()}",
                    "estimated_days_left":7}"""
            )
        }
        val body = response.bodyAsText()
        assertEquals(HttpStatusCode.UnprocessableEntity, response.status, "body was: $body")

        val error = Json.parseToJsonElement(body).jsonObject["error"]!!.jsonObject
        assertEquals("VALIDATION_ERROR", error["code"]!!.jsonPrimitive.content)
        assertEquals(0, countFoods())
    }

    @Test
    fun `broken json returns 400`() = withApp {
        val response = client.post("/api/v1/foods") {
            contentType(ContentType.Application.Json)
            setBody("{bad")
        }
        val body = response.bodyAsText()
        assertEquals(HttpStatusCode.BadRequest, response.status, "body was: $body")

        val error = Json.parseToJsonElement(body).jsonObject["error"]!!.jsonObject
        assertEquals("INVALID_INPUT", error["code"]!!.jsonPrimitive.content)
    }

    @Test
    fun `invalid storage location returns 422`() = withApp {
        expectValidationError(foodJson(location = "garage"))
    }

    @Test
    fun `freshness score above 1 returns 422`() = withApp {
        expectValidationError(foodJson(score = "1.5"))
    }

    @Test
    fun `wrong storage date format returns 422`() = withApp {
        expectValidationError(foodJson(date = "07-11-2026"))
    }

    @Test
    fun `missing estimated days left returns 422`() = withApp {
        expectValidationError(foodJson(days = null))
    }

    @Test
    fun `negative estimated days left returns 422`() = withApp {
        expectValidationError(foodJson(days = "-1"))
    }

    @Test
    fun `freshness score is rounded to 3 decimals and matches what GET returns`() = withApp {
        val created = postFood(foodJson(score = "0.87654"))
        assertEquals("0.877", created["freshness_score"]!!.jsonPrimitive.content)

        val id = created["id"]!!.jsonPrimitive.content
        val fetched = Json.parseToJsonElement(client.get("/api/v1/foods/$id").bodyAsText()).jsonObject
        assertEquals("0.877", fetched["freshness_score"]!!.jsonPrimitive.content)
    }

    @Test
    fun `estimated days left above the maximum returns 422`() = withApp {
        expectValidationError(foodJson(days = "3651"))
    }

    @Test
    fun `name outside the 10 classes returns 422`() = withApp {
        expectValidationError(foodJson(name="Egg"))
    }

    @Test
    fun `packaged food without freshness score allows free name`() = withApp {
        val created = postFood(foodJson(name = "Susu UHT", score = null))
        assertEquals("Susu UHT", created["name"]!!.jsonPrimitive.content)
        assertEquals(JsonNull, created["freshness_score"])
        assertEquals(1, countFoods())
    }

    @Test
    fun `packaged food with name over 100 chars returns 422`() = withApp {
        expectValidationError(foodJson(name = "a".repeat(101), score = null))
    }

    @Test
    fun `freshness score just below 0_30 returns 422`() = withApp {
        expectValidationError(foodJson(score = "0.29"))
    }

    @Test
    fun `freshness score exactly 0_30 is accepted`() = withApp {
        val created = postFood(foodJson(score="0.30"))
        assertEquals("0.3",created["freshness_score"]!!.jsonPrimitive.content)
        assertEquals(1,countFoods())
    }

    @Test
    fun `lowercase name is stored with the official settings`() = withApp {
        val created = postFood(foodJson(name="tomato"))
        assertEquals("Tomato",created["name"]!!.jsonPrimitive.content)
    }
}