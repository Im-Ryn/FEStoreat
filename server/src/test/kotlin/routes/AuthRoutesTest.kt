package routes

import com.storeat.config.JwtConfig
import io.ktor.client.request.bearerAuth
import io.ktor.client.request.get
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.HttpStatusCode
import io.ktor.http.contentType
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import java.time.Instant
import java.util.UUID
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotEquals
import kotlin.test.assertTrue

class AuthRoutesTest {

    @BeforeTest
    fun setUp() = cleanUsers()

    @Test
    fun `register succeeds with 201, returns bearer token, and hashes password with bcrypt`() = withApp {
        val response = client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"Budi Kost","email":"budi@storeat.id","password":"password123"}""")
        }
        val bodyText = response.bodyAsText()
        assertEquals(HttpStatusCode.Created, response.status, bodyText)

        val json = Json.parseToJsonElement(bodyText).jsonObject
        val token = json["access_token"]!!.jsonPrimitive.content
        assertTrue(token.isNotBlank())
        assertEquals("Bearer", json["token_type"]!!.jsonPrimitive.content)
        assertEquals(JwtConfig.DEFAULT_EXPIRES_IN_SECONDS, json["expires_in"]!!.jsonPrimitive.long)

        val user = json["user"]!!.jsonObject
        assertEquals("Budi Kost", user["name"]!!.jsonPrimitive.content)
        assertEquals("budi@storeat.id", user["email"]!!.jsonPrimitive.content)
        assertTrue(user["id"]!!.jsonPrimitive.content.isNotBlank())
        assertFalse(user.containsKey("password_hash"))
        assertFalse(bodyText.contains("password123"))

        // Verify password is stored as BCrypt hash (cost >= 10), never plaintext.
        testConnection().use { conn ->
            conn.prepareStatement("SELECT password_hash FROM users WHERE lower(email) = lower(?)").use { ps ->
                ps.setString(1, "budi@storeat.id")
                ps.executeQuery().use { rs ->
                    assertTrue(rs.next())
                    val hash = rs.getString("password_hash")
                    assertNotEquals("password123", hash)
                    assertTrue(hash.startsWith("\$2a\$10\$") || hash.startsWith("\$2b\$10\$"), "Unexpected hash: $hash")
                }
            }
        }
    }

    @Test
    fun `register rejects duplicate email regardless of casing with 409 EMAIL_ALREADY_EXISTS`() = withApp {
        val first = client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"Siti","email":"Siti@Storeat.id","password":"password123"}""")
        }
        assertEquals(HttpStatusCode.Created, first.status)

        val duplicate = client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"Siti Lain","email":"siti@storeat.id","password":"password456"}""")
        }
        assertEquals(HttpStatusCode.Conflict, duplicate.status)
        val error = Json.parseToJsonElement(duplicate.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("EMAIL_ALREADY_EXISTS", error["code"]!!.jsonPrimitive.content)
        assertTrue(error["message"]!!.jsonPrimitive.content.isNotBlank())
    }

    @Test
    fun `register rejects password shorter than 8 characters with 422 VALIDATION_ERROR`() = withApp {
        val response = client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"Andi","email":"andi@storeat.id","password":"short77"}""")
        }
        assertEquals(HttpStatusCode.UnprocessableEntity, response.status)
        val error = Json.parseToJsonElement(response.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("VALIDATION_ERROR", error["code"]!!.jsonPrimitive.content)
    }

    @Test
    fun `register rejects invalid name or email format with 422 VALIDATION_ERROR`() = withApp {
        val blankName = client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"   ","email":"andi@storeat.id","password":"password123"}""")
        }
        assertEquals(HttpStatusCode.UnprocessableEntity, blankName.status)

        val tooLongName = "a".repeat(101)
        val longNameRes = client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"$tooLongName","email":"andi@storeat.id","password":"password123"}""")
        }
        assertEquals(HttpStatusCode.UnprocessableEntity, longNameRes.status)

        val invalidEmail = client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"Andi","email":"bukan-email","password":"password123"}""")
        }
        assertEquals(HttpStatusCode.UnprocessableEntity, invalidEmail.status)
        val error = Json.parseToJsonElement(invalidEmail.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("VALIDATION_ERROR", error["code"]!!.jsonPrimitive.content)
    }

    @Test
    fun `login succeeds with 200 and case-insensitive email`() = withApp {
        client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"Rina","email":"rina@storeat.id","password":"secretpassword"}""")
        }

        val login = client.post("/api/v1/auth/login") {
            contentType(ContentType.Application.Json)
            setBody("""{"email":"RINA@STOREAT.ID","password":"secretpassword"}""")
        }
        val bodyText = login.bodyAsText()
        assertEquals(HttpStatusCode.OK, login.status, bodyText)

        val json = Json.parseToJsonElement(bodyText).jsonObject
        assertTrue(json["access_token"]!!.jsonPrimitive.content.isNotBlank())
        assertEquals("Bearer", json["token_type"]!!.jsonPrimitive.content)
        assertEquals(JwtConfig.DEFAULT_EXPIRES_IN_SECONDS, json["expires_in"]!!.jsonPrimitive.long)

        val user = json["user"]!!.jsonObject
        assertEquals("Rina", user["name"]!!.jsonPrimitive.content)
        assertEquals("rina@storeat.id", user["email"]!!.jsonPrimitive.content)
        assertFalse(user.containsKey("password_hash"))
    }

    @Test
    fun `login with wrong password or unknown email returns identical generic 401 INVALID_CREDENTIALS`() = withApp {
        client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"Dina","email":"dina@storeat.id","password":"correctpassword"}""")
        }

        val wrongPassword = client.post("/api/v1/auth/login") {
            contentType(ContentType.Application.Json)
            setBody("""{"email":"dina@storeat.id","password":"wrongpassword"}""")
        }
        assertEquals(HttpStatusCode.Unauthorized, wrongPassword.status)
        val wrongPwError = Json.parseToJsonElement(wrongPassword.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("INVALID_CREDENTIALS", wrongPwError["code"]!!.jsonPrimitive.content)

        val unknownEmail = client.post("/api/v1/auth/login") {
            contentType(ContentType.Application.Json)
            setBody("""{"email":"tidakada@storeat.id","password":"correctpassword"}""")
        }
        assertEquals(HttpStatusCode.Unauthorized, unknownEmail.status)
        val unknownError = Json.parseToJsonElement(unknownEmail.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("INVALID_CREDENTIALS", unknownError["code"]!!.jsonPrimitive.content)

        // Generic message must not leak whether the email is registered.
        assertEquals(wrongPwError["message"]!!.jsonPrimitive.content, unknownError["message"]!!.jsonPrimitive.content)
    }

    @Test
    fun `auth me returns 200 user profile with valid token`() = withApp {
        val registerRes = client.post("/api/v1/auth/register") {
            contentType(ContentType.Application.Json)
            setBody("""{"name":"Tono","email":"tono@storeat.id","password":"password123"}""")
        }
        val registerJson = Json.parseToJsonElement(registerRes.bodyAsText()).jsonObject
        val token = registerJson["access_token"]!!.jsonPrimitive.content
        val registeredId = registerJson["user"]!!.jsonObject["id"]!!.jsonPrimitive.content

        val meRes = client.get("/api/v1/auth/me") {
            bearerAuth(token)
        }
        assertEquals(HttpStatusCode.OK, meRes.status)
        val meJson = Json.parseToJsonElement(meRes.bodyAsText()).jsonObject
        assertEquals(registeredId, meJson["id"]!!.jsonPrimitive.content)
        assertEquals("Tono", meJson["name"]!!.jsonPrimitive.content)
        assertEquals("tono@storeat.id", meJson["email"]!!.jsonPrimitive.content)
        assertFalse(meJson.containsKey("password_hash"))
    }

    @Test
    fun `auth me returns 401 UNAUTHORIZED when token is missing, malformed, or expired`() = withApp {
        val missing = client.get("/api/v1/auth/me")
        assertEquals(HttpStatusCode.Unauthorized, missing.status)
        val missingError = Json.parseToJsonElement(missing.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("UNAUTHORIZED", missingError["code"]!!.jsonPrimitive.content)

        val malformed = client.get("/api/v1/auth/me") {
            bearerAuth("not-a-valid-jwt")
        }
        assertEquals(HttpStatusCode.Unauthorized, malformed.status)
        val malformedError = Json.parseToJsonElement(malformed.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("UNAUTHORIZED", malformedError["code"]!!.jsonPrimitive.content)

        val expiredConfig = JwtConfig(
            secret = System.getenv("JWT_SECRET") ?: error("JWT_SECRET not set in test"),
            expiresInSeconds = 1L
        )
        val expiredToken = expiredConfig.generateToken(
            userId = UUID.randomUUID(),
            now = Instant.now().minusSeconds(3600)
        )
        val expired = client.get("/api/v1/auth/me") {
            bearerAuth(expiredToken)
        }
        assertEquals(HttpStatusCode.Unauthorized, expired.status)
        val expiredError = Json.parseToJsonElement(expired.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("UNAUTHORIZED", expiredError["code"]!!.jsonPrimitive.content)

        val forgedToken = JwtConfig(secret = "completely-different-secret-key-for-forgery").generateToken(UUID.randomUUID())
        val forged = client.get("/api/v1/auth/me") {
            bearerAuth(forgedToken)
        }
        assertEquals(HttpStatusCode.Unauthorized, forged.status)
        val forgedError = Json.parseToJsonElement(forged.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("UNAUTHORIZED", forgedError["code"]!!.jsonPrimitive.content)

        val validConfig = JwtConfig(secret = System.getenv("JWT_SECRET") ?: error("JWT_SECRET not set in test"))
        val ghostUserToken = validConfig.generateToken(UUID.randomUUID())
        val ghostUser = client.get("/api/v1/auth/me") {
            bearerAuth(ghostUserToken)
        }
        assertEquals(HttpStatusCode.Unauthorized, ghostUser.status)
        val ghostError = Json.parseToJsonElement(ghostUser.bodyAsText()).jsonObject["error"]!!.jsonObject
        assertEquals("UNAUTHORIZED", ghostError["code"]!!.jsonPrimitive.content)
    }
}
