package routes

import io.ktor.client.request.get
import io.ktor.client.request.patch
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
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

class FoodPatchTest {

    @BeforeTest
    fun setUp() = cleanFoods()

    private fun foodBody(name: String, location: String, days: Int) =
        """{"name":"$name","storage_location":"$location","freshness_score":0.85,
            "storage_date":"${todayJakarta()}","estimated_days_left":$days}"""

    private suspend fun ApplicationTestBuilder.patchFood(
        id: String,
        requestBody: String
    ): Pair<HttpStatusCode, JsonObject> {
        val response = client.patch("/api/v1/foods/$id") {
            contentType(ContentType.Application.Json)
            setBody(requestBody)
        }
        return response.status to Json.parseToJsonElement(response.bodyAsText()).jsonObject
    }

    private suspend fun ApplicationTestBuilder.getFood(id: String): JsonObject =
        Json.parseToJsonElement(client.get("/api/v1/foods/$id").bodyAsText()).jsonObject

    private fun JsonObject.str(key: String) = this[key]!!.jsonPrimitive.content

    private fun JsonObject.errorCode() = this["error"]!!.jsonObject["code"]!!.jsonPrimitive.content

    @Test
    fun `changing location with a new estimate recalculates expiry`() = withApp {
        // The client's estimate is used as-is, not the shelf_life_rules value
        val created = postFood(foodBody("Tomato", "chiller", 7))
        val id = created.str("id")

        val (code, json) = patchFood(id, """{"storage_location":"freezer","estimated_days_left":30}""")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals("freezer", json.str("storage_location"))
        assertEquals("30", json.str("estimated_days_left"))
        assertEquals(todayJakarta().plusDays(30).toString(), json.str("expiry_date"))
        assertEquals("30", json.str("days_left"))
        assertEquals("fresh", json.str("status"))
        assertEquals(created.str("created_at"), json.str("created_at"))

        val saved = getFood(id)
        assertEquals("freezer", saved.str("storage_location"))
        assertEquals("30", saved.str("estimated_days_left"))
    }

    @Test
    fun `moving to pantry with zero days gives expired status`() = withApp {
        val id = postFood(foodBody("Chicken", "chiller", 1)).str("id")

        val (code, json) = patchFood(id, """{"storage_location":"pantry","estimated_days_left":0}""")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals("0", json.str("estimated_days_left"))
        assertEquals("0", json.str("days_left"))
        assertEquals("expired", json.str("status"))
    }

    @Test
    fun `changing only the name keeps the estimate`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 5)).str("id")

        val (code, json) = patchFood(id, """{"name":"banana"}""")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals("Banana", json.str("name"))
        assertEquals("chiller", json.str("storage_location"))
        assertEquals("5", json.str("estimated_days_left"))
    }

    @Test
    fun `sending the same location without an estimate keeps the estimate`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 5)).str("id")

        val (code, json) = patchFood(id, """{"storage_location":"chiller"}""")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals("5", json.str("estimated_days_left"))
    }

    @Test
    fun `changing location without an estimate returns 422`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 7)).str("id")

        val (code, json) = patchFood(id, """{"storage_location":"freezer"}""")

        assertEquals(HttpStatusCode.UnprocessableEntity, code, "body was: $json")
        assertEquals("VALIDATION_ERROR", json.errorCode())
        assertEquals("chiller", getFood(id).str("storage_location"))
    }

    @Test
    fun `negative estimate returns 422`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 7)).str("id")

        val (code, json) = patchFood(id, """{"storage_location":"freezer","estimated_days_left":-1}""")

        assertEquals(HttpStatusCode.UnprocessableEntity, code, "body was: $json")
        assertEquals("VALIDATION_ERROR", json.errorCode())
    }

    @Test
    fun `estimate above the maximum returns 422`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 7)).str("id")

        val (code, json) = patchFood(id, """{"estimated_days_left":3651}""")

        assertEquals(HttpStatusCode.UnprocessableEntity, code, "body was: $json")
        assertEquals("VALIDATION_ERROR", json.errorCode())
    }

    @Test
    fun `invalid storage location returns 422`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 7)).str("id")

        val (code, json) = patchFood(id, """{"storage_location":"garage"}""")

        assertEquals(HttpStatusCode.UnprocessableEntity, code, "body was: $json")
        assertEquals("VALIDATION_ERROR", json.errorCode())
    }

    @Test
    fun `empty name returns 422`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 7)).str("id")

        val (code, json) = patchFood(id, """{"name":""}""")

        assertEquals(HttpStatusCode.UnprocessableEntity, code, "body was: $json")
        assertEquals("VALIDATION_ERROR", json.errorCode())
    }

    @Test
    fun `packaged food can be renamed to any free name`() = withApp {
        val id = postFood(
            """{"name":"Susu UHT","storage_location":"chiller",
                "storage_date":"${todayJakarta()}","estimated_days_left":7}"""
        ).str("id")

        val (code, json) = patchFood(id, """{"name":"Susu UHT Cokelat"}""")

        assertEquals(HttpStatusCode.OK, code, "body was: $json")
        assertEquals("Susu UHT Cokelat", json.str("name"))
        assertEquals("Susu UHT Cokelat", getFood(id).str("name"))
    }

    @Test
    fun `fresh food cannot be renamed outside the 10 classes`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 7)).str("id")

        val (code, json) = patchFood(id, """{"name":"Egg"}""")

        assertEquals(HttpStatusCode.UnprocessableEntity, code, "body was: $json")
        assertEquals("VALIDATION_ERROR", json.errorCode())
        assertEquals("Tomato", getFood(id).str("name"))
    }

    @Test
    fun `name over 100 chars returns 422`() = withApp {
        val id = postFood(
            """{"name":"Susu UHT","storage_location":"chiller",
                "storage_date":"${todayJakarta()}","estimated_days_left":7}"""
        ).str("id")

        val (code, json) = patchFood(id, """{"name":"${"a".repeat(101)}"}""")

        assertEquals(HttpStatusCode.UnprocessableEntity, code, "body was: $json")
        assertEquals("VALIDATION_ERROR", json.errorCode())
    }

    @Test
    fun `empty body returns 422`() = withApp {
        val id = postFood(foodBody("Tomato", "chiller", 7)).str("id")

        val (code, json) = patchFood(id, "{}")

        assertEquals(HttpStatusCode.UnprocessableEntity, code, "body was: $json")
        assertEquals("VALIDATION_ERROR", json.errorCode())
    }

    @Test
    fun `unknown id returns 404`() = withApp {
        val (code, json) = patchFood(
            "00000000-0000-0000-0000-000000000000",
            """{"name":"Tomato"}"""
        )

        assertEquals(HttpStatusCode.NotFound, code, "body was: $json")
        assertEquals("FOOD_NOT_FOUND", json.errorCode())
    }

    @Test
    fun `malformed id returns 400`() = withApp {
        val (code, json) = patchFood("abc", """{"name":"Tomato"}""")

        assertEquals(HttpStatusCode.BadRequest, code, "body was: $json")
        assertEquals("INVALID_INPUT", json.errorCode())
    }
}