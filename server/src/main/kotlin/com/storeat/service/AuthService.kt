package com.storeat.service

import com.storeat.config.JwtConfig
import com.storeat.exception.EmailAlreadyExistsException
import com.storeat.exception.InvalidCredentialsException
import com.storeat.exception.UnauthorizedException
import com.storeat.exception.ValidationException
import com.storeat.model.AuthResponse
import com.storeat.model.LoginRequest
import com.storeat.model.RegisterRequest
import com.storeat.model.User
import com.storeat.model.UserResponse
import com.storeat.repository.UserRepository
import org.mindrot.jbcrypt.BCrypt
import java.time.Instant
import java.util.UUID

class AuthService(
    private val userRepository: UserRepository,
    private val jwtConfig: JwtConfig
) {
    fun register(request: RegisterRequest): AuthResponse {
        val name = request.name?.trim()
        if (name.isNullOrEmpty() || name.length > MAX_NAME_LENGTH) {
            throw ValidationException("name wajib diisi (1-$MAX_NAME_LENGTH karakter)")
        }

        val email = request.email?.trim()?.lowercase()
        if (email.isNullOrEmpty() || email.length > MAX_EMAIL_LENGTH || !EMAIL_REGEX.matches(email)) {
            throw ValidationException("Format email tidak valid")
        }

        val password = request.password
        if (password == null || password.length < MIN_PASSWORD_LENGTH) {
            throw ValidationException("password minimal $MIN_PASSWORD_LENGTH karakter")
        }
        if (password.toByteArray(Charsets.UTF_8).size > MAX_BCRYPT_BYTES) {
            throw ValidationException("password maksimal $MAX_BCRYPT_BYTES byte")
        }

        if (userRepository.findByEmail(email) != null) {
            throw EmailAlreadyExistsException()
        }

        val now = Instant.now()
        val user = User(
            id = UUID.randomUUID(),
            name = name,
            email = email,
            passwordHash = BCrypt.hashpw(password, BCrypt.gensalt(BCRYPT_COST)),
            createdAt = now,
            updatedAt = now
        )

        val saved = userRepository.insert(user)
        return buildAuthResponse(saved)
    }

    fun login(request: LoginRequest): AuthResponse {
        val email = request.email?.trim()
        val password = request.password
        if (email.isNullOrEmpty() || password.isNullOrEmpty()) {
            throw InvalidCredentialsException()
        }
        if (password.toByteArray(Charsets.UTF_8).size > MAX_BCRYPT_BYTES) {
            throw InvalidCredentialsException()
        }

        val user = userRepository.findByEmail(email)
        if (user == null) {
            // Match BCrypt verification time so response latency does not leak registered emails.
            BCrypt.checkpw(password, DUMMY_BCRYPT_HASH)
            throw InvalidCredentialsException()
        }

        if (!BCrypt.checkpw(password, user.passwordHash)) {
            throw InvalidCredentialsException()
        }

        return buildAuthResponse(user)
    }

    fun getProfile(userId: UUID): UserResponse {
        val user = userRepository.findById(userId)
            ?: throw UnauthorizedException()
        return user.toResponse()
    }

    private fun buildAuthResponse(user: User) = AuthResponse(
        accessToken = jwtConfig.generateToken(user.id),
        tokenType = "Bearer",
        expiresIn = jwtConfig.expiresInSeconds,
        user = user.toResponse()
    )

    private fun User.toResponse() = UserResponse(
        id = id.toString(),
        name = name,
        email = email
    )

    companion object {
        private const val MAX_NAME_LENGTH = 100
        private const val MAX_EMAIL_LENGTH = 255
        private const val MIN_PASSWORD_LENGTH = 8
        private const val MAX_BCRYPT_BYTES = 72
        private const val BCRYPT_COST = 10
        private val DUMMY_BCRYPT_HASH: String = BCrypt.hashpw("dummy-password-for-timing", BCrypt.gensalt(BCRYPT_COST))
        private val EMAIL_REGEX =
            Regex("^[A-Za-z0-9+_-]+(\\.[A-Za-z0-9+_-]+)*@([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?\\.)+[A-Za-z]{2,}$")
    }
}
