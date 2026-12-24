package routes

import io.ktor.client.request.delete
import io.ktor.client.request.get
import io.ktor.client.statement.bodyAsText
import io.ktor.http.HttpStatusCode
import java.time.LocalDate
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

class FoodDeleteTest {

    @BeforeTest
    fun setUp() = cleanFoods()

    private fun foodBody(name: String) =
        """{"name":"$name","storage_location":"chiller","freshness_score":0.85,
            "storage_date":"${LocalDate.now()}","estimated_days_left":7}"""

    private fun errorCode(text: String) =
        Json.parseToJsonElement(text).jsonObject["error"]!!.jsonObject["code"]!!.jsonPrimitive.content

    @Test
    fun `delete returns 204 with no body and the food is gone`() = withApp {
        val id = postFood(foodBody("Tomato"))["id"]!!.jsonPrimitive.content

        val response = client.delete("/api/v1/foods/$id")

        assertEquals(HttpStatusCode.NoContent, response.status)
        assertEquals("", response.bodyAsText())
        assertEquals(0, countFoods())
        assertEquals(HttpStatusCode.NotFound, client.get("/api/v1/foods/$id").status)
    }

    @Test
    fun `deleting twice returns 404 the second time`() = withApp {
        val id = postFood(foodBody("Tomato"))["id"]!!.jsonPrimitive.content
        client.delete("/api/v1/foods/$id")

        val response = client.delete("/api/v1/foods/$id")

        assertEquals(HttpStatusCode.NotFound, response.status)
        assertEquals("FOOD_NOT_FOUND", errorCode(response.bodyAsText()))
    }

    @Test
    fun `delete unknown id returns 404`() = withApp {
        val response = client.delete("/api/v1/foods/00000000-0000-0000-0000-000000000000")

        assertEquals(HttpStatusCode.NotFound, response.status)
        assertEquals("FOOD_NOT_FOUND", errorCode(response.bodyAsText()))
    }

    @Test
    fun `delete malformed id returns 400`() = withApp {
        val response = client.delete("/api/v1/foods/abc")

        assertEquals(HttpStatusCode.BadRequest, response.status)
        assertEquals("INVALID_INPUT", errorCode(response.bodyAsText()))
    }

    @Test
    fun `deleting one food leaves the others`() = withApp {
        val first = postFood(foodBody("Tomato"))["id"]!!.jsonPrimitive.content
        val second = postFood(foodBody("Carrot"))["id"]!!.jsonPrimitive.content

        client.delete("/api/v1/foods/$first")

        assertEquals(1, countFoods())
        assertEquals(HttpStatusCode.OK, client.get("/api/v1/foods/$second").status)
    }
}