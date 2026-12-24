package service

import com.storeat.config.JwtConfig
import com.storeat.exception.EmailAlreadyExistsException
import com.storeat.exception.InvalidCredentialsException
import com.storeat.exception.UnauthorizedException
import com.storeat.exception.ValidationException
import com.storeat.model.LoginRequest
import com.storeat.model.RegisterRequest
import com.storeat.model.User
import com.storeat.repository.UserRepository
import com.storeat.service.AuthService
import java.time.Instant
import java.util.UUID
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AuthServiceTest {

    private class InMemoryUserRepository : UserRepository {
        private val byId = mutableMapOf<UUID, User>()

        override fun insert(user: User): User {
            if (findByEmail(user.email) != null) throw EmailAlreadyExistsException()
            byId[user.id] = user
            return user
        }

        override fun findByEmail(email: String): User? =
            byId.values.firstOrNull { it.email.equals(email, ignoreCase = true) }

        override fun findById(id: UUID): User? = byId[id]
    }

    private fun newService(): Pair<AuthService, InMemoryUserRepository> {
        val repo = InMemoryUserRepository()
        val jwt = JwtConfig(secret = "unit-test-jwt-secret-key-min-32-chars")
        return AuthService(repo, jwt) to repo
    }

    @Test
    fun `jwt config fails explicitly when JWT_SECRET is missing or blank`() {
        assertFailsWith<IllegalStateException> { JwtConfig.fromEnv(null) }
        assertFailsWith<IllegalStateException> { JwtConfig.fromEnv("") }
        assertFailsWith<IllegalStateException> { JwtConfig.fromEnv("   ") }
    }

    @Test
    fun `toString redacts passwords and password hashes`() {
        val register = RegisterRequest("Budi", "budi@storeat.id", "SuperSecret123")
        val login = LoginRequest("budi@storeat.id", "SuperSecret123")
        val user = User(UUID.randomUUID(), "Budi", "budi@storeat.id", "\$2a\$10\$fakehashvalue", Instant.now(), Instant.now())

        assertFalse(register.toString().contains("SuperSecret123"))
        assertFalse(login.toString().contains("SuperSecret123"))
        assertFalse(user.toString().contains("fakehashvalue"))
    }

    @Test
    fun `register rejects malformed email edge cases and accepts valid subaddress emails`() {
        val (service, _) = newService()
        for (bad in listOf("a..b@storeat.id", ".a@storeat.id", "a@-storeat.id", "a@storeat-.id", "a@storeat.c")) {
            assertFailsWith<ValidationException>("Expected $bad to fail") {
                service.register(RegisterRequest("Budi", bad, "password123"))
            }
        }

        val ok = service.register(RegisterRequest("Budi", "Budi.Santoso+1@sub.kampus.ac.id", "password123"))
        assertEquals("budi.santoso+1@sub.kampus.ac.id", ok.user.email)
        assertEquals("Bearer", ok.tokenType)
        assertEquals(JwtConfig.DEFAULT_EXPIRES_IN_SECONDS, ok.expiresIn)
    }

    @Test
    fun `register hashes with bcrypt, login is case-insensitive, and missing user profile is unauthorized`() {
        val (service, repo) = newService()
        val registered = service.register(RegisterRequest("Siti", "Siti@Storeat.id", "password123"))
        val stored = repo.findById(UUID.fromString(registered.user.id))!!
        assertTrue(stored.passwordHash.startsWith("\$2a\$10\$") || stored.passwordHash.startsWith("\$2b\$10\$"))

        val loggedIn = service.login(LoginRequest("SITI@STOREAT.ID", "password123"))
        assertEquals(registered.user.id, loggedIn.user.id)

        val wrongPw = assertFailsWith<InvalidCredentialsException> {
            service.login(LoginRequest("siti@storeat.id", "wrongpassword"))
        }
        val unknownEmail = assertFailsWith<InvalidCredentialsException> {
            service.login(LoginRequest("nobody@storeat.id", "password123"))
        }
        assertEquals(wrongPw.message, unknownEmail.message)

        assertFailsWith<UnauthorizedException> {
            service.getProfile(UUID.randomUUID())
        }
    }
}
