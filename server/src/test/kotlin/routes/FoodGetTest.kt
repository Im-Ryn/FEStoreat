package routes

import io.ktor.client.request.get
import io.ktor.client.statement.bodyAsText
import io.ktor.http.HttpStatusCode
import io.ktor.server.testing.ApplicationTestBuilder
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

class FoodGetTest {

    @BeforeTest
    fun setUp() = cleanFoods()

    private fun foodBody(name: String, location: String, storedDaysAgo: Long, days: Int): String {
        val storageDate = todayJakarta().minusDays(storedDaysAgo)
        return """{"name":"$name","storage_location":"$location","freshness_score":0.85,
            "storage_date":"$storageDate","estimated_days_left":$days}"""
    }

    // Tomato: 10 days left (fresh), Banana: 2 days left (critical), Chicken: -3 days (expired)
    private suspend fun ApplicationTestBuilder.seedThree() {
        postFood(foodBody("Tomato", "chiller", 0, 10))
        postFood(foodBody("Banana", "pantry", 0, 2))
        postFood(foodBody("Chicken", "freezer", 6, 3))
    }

    private suspend fun ApplicationTestBuilder.getJson(path: String): Pair<HttpStatusCode, JsonObject> {
        val response = client.get(path)
        val text = response.bodyAsText()
        return response.status to Json.parseToJsonElement(text).jsonObject
    }

    private fun JsonObject.errorCode() =
        this["error"]!!.jsonObject["code"]!!.jsonPrimitive.content

    private fun JsonObject.names() =
        this["data"]!!.jsonArray.map { it.jsonObject["name"]!!.jsonPrimitive.content }

    private fun JsonObject.pagination(key: String) =
        this["pagination"]!!.jsonObject[key]!!.jsonPrimitive.content

    @Test
    fun `get by id returns the saved food`() = withApp {
        val created = postFood(foodBody("Tomato", "chiller", 0, 7))
        val id = created["id"]!!.jsonPrimitive.content

        val (code, json) = getJson("/api/v1/foods/$id")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals(id, json["id"]!!.jsonPrimitive.content)
        assertEquals("Tomato", json["name"]!!.jsonPrimitive.content)
        assertEquals("7", json["days_left"]!!.jsonPrimitive.content)
        assertEquals("fresh", json["status"]!!.jsonPrimitive.content)
    }

    @Test
    fun `get unknown id returns 404`() = withApp {
        val (code, json) = getJson("/api/v1/foods/00000000-0000-0000-0000-000000000000")

        assertEquals(HttpStatusCode.NotFound, code, "body was: $json")
        assertEquals("FOOD_NOT_FOUND", json.errorCode())
    }

    @Test
    fun `get malformed id returns 400`() = withApp {
        val (code, json) = getJson("/api/v1/foods/abc")

        assertEquals(HttpStatusCode.BadRequest, code, "body was: $json")
        assertEquals("INVALID_INPUT", json.errorCode())
    }

    @Test
    fun `list is ordered by soonest expiry and has pagination`() = withApp {
        seedThree()

        val (code, json) = getJson("/api/v1/foods")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals(listOf("Chicken", "Banana", "Tomato"), json.names())
        assertEquals("1", json.pagination("page"))
        assertEquals("20", json.pagination("limit"))
        assertEquals("3", json.pagination("total_items"))
        assertEquals("1", json.pagination("total_pages"))
    }

    @Test
    fun `filter by status returns only matching foods`() = withApp {
        seedThree()
        postFood(foodBody("Carrot", "chiller", 0, 4))
        val expected = mapOf(
            "fresh" to "Tomato",
            "expiring_soon" to "Carrot",
            "critical" to "Banana",
            "expired" to "Chicken"
        )

        for ((status, name) in expected) {
            val (code, json) = getJson("/api/v1/foods?status=$status")
            assertEquals(HttpStatusCode.OK, code, "status=$status body was: $json")
            assertEquals(listOf(name), json.names(), "status=$status")
        }
    }

    @Test
    fun `filter by storage location returns only matching foods`() = withApp {
        seedThree()

        val (code, json) = getJson("/api/v1/foods?storage_location=chiller")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals(listOf("Tomato"), json.names())
    }

    @Test
    fun `filters with no match return empty data and zero pages`() = withApp {
        seedThree()

        val (code, json) = getJson("/api/v1/foods?status=fresh&storage_location=pantry")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals(emptyList(), json.names())
        assertEquals("0", json.pagination("total_items"))
        assertEquals("0", json.pagination("total_pages"))
    }

    @Test
    fun `second page returns the remaining item`() = withApp {
        seedThree()

        val (code, json) = getJson("/api/v1/foods?limit=2&page=2")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals(listOf("Tomato"), json.names())
        assertEquals("3", json.pagination("total_items"))
        assertEquals("2", json.pagination("total_pages"))
    }

    @Test
    fun `invalid query parameters return 422`() = withApp {
        for (query in listOf("status=abc", "storage_location=garage", "page=0", "limit=500")) {
            val (code, json) = getJson("/api/v1/foods?$query")
            assertEquals(HttpStatusCode.UnprocessableEntity, code, "$query body was: $json")
            assertEquals("VALIDATION_ERROR", json.errorCode(), query)
        }
    }

    @Test
    fun `empty database returns empty list`() = withApp {
        val (code, json) = getJson("/api/v1/foods")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals(emptyList(), json.names())
        assertEquals("0", json.pagination("total_pages"))
    }
}