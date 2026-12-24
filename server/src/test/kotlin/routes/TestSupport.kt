package routes

import com.storeat.module
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.HttpStatusCode
import io.ktor.http.contentType
import io.ktor.server.testing.ApplicationTestBuilder
import io.ktor.server.testing.testApplication
import io.ktor.client.engine.HttpClientEngine
import io.ktor.client.engine.cio.CIO
import java.sql.DriverManager
import java.time.LocalDate
import java.time.ZoneId
import io.ktor.client.statement.bodyAsText
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject

private val JAKARTA_ZONE: ZoneId = ZoneId.of("Asia/Jakarta")

fun todayJakarta(): LocalDate = LocalDate.now(JAKARTA_ZONE)

fun testConnection() = DriverManager.getConnection(
    System.getenv("DB_URL") ?: error("DB_URL is not set"),
    System.getenv("DB_USER") ?: error("DB_USER is not set"),
    System.getenv("DB_PASSWORD") ?: error("DB_PASSWORD is not set")
).also { conn ->
    check(conn.metaData.url.contains("_test")) {
        "Refusing to touch a database that is not a test database: ${conn.metaData.url}"
    }
}

fun applySchema() {
    val sql = object {}.javaClass.getResource("/db/schema.sql")!!.readText()
    testConnection().use { conn ->
        conn.createStatement().use { it.execute(sql) }
    }
}

fun cleanFoods() {
    applySchema()
    testConnection().use { conn ->
        conn.createStatement().use { it.execute("DELETE FROM foods") }
    }
}

fun cleanUsers() {
    applySchema()
    testConnection().use { conn ->
        conn.createStatement().use { it.execute("DELETE FROM users") }
    }
}

fun countFoods(): Int =
    testConnection().use { conn ->
        conn.createStatement().use { st ->
            st.executeQuery("SELECT COUNT(*) FROM foods").use { rs -> rs.next(); rs.getInt(1) }
        }
    }

fun withApp(
    mlEngine: HttpClientEngine = CIO.create(),
    block: suspend ApplicationTestBuilder.() -> Unit
) = testApplication {
    application { module(mlEngine) }
    block()
}

suspend fun ApplicationTestBuilder.postFood(requestBody: String): JsonObject {
    val response = client.post("/api/v1/foods") {
        contentType(ContentType.Application.Json)
        setBody(requestBody)
    }
    val text = response.bodyAsText()
    check(response.status == HttpStatusCode.Created) {
        "setup POST failed: ${response.status} body was: $text"
    }
    return Json.parseToJsonElement(text).jsonObject
}