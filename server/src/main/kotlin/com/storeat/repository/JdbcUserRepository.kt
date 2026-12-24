package com.storeat.repository

import com.storeat.exception.EmailAlreadyExistsException
import com.storeat.model.User
import java.sql.ResultSet
import java.sql.SQLException
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.util.UUID
import javax.sql.DataSource

class JdbcUserRepository(private val dataSource: DataSource) : UserRepository {

    override fun insert(user: User): User {
        val sql = """
            INSERT INTO users (id, name, email, password_hash, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """.trimIndent()

        try {
            dataSource.connection.use { conn ->
                conn.prepareStatement(sql).use { ps ->
                    ps.setObject(1, user.id)
                    ps.setString(2, user.name)
                    ps.setString(3, user.email)
                    ps.setString(4, user.passwordHash)
                    ps.setObject(5, user.createdAt.atOffset(ZoneOffset.UTC))
                    ps.setObject(6, user.updatedAt.atOffset(ZoneOffset.UTC))
                    ps.executeUpdate()
                }
            }
        } catch (e: SQLException) {
            // PostgreSQL SQLState 23505 = unique_violation (e.g. concurrent register with same email).
            if (e.sqlState == "23505") throw EmailAlreadyExistsException()
            throw e
        }
        return user
    }

    override fun findByEmail(email: String): User? {
        val sql = "SELECT * FROM users WHERE lower(email) = lower(?)"
        return dataSource.connection.use { conn ->
            conn.prepareStatement(sql).use { ps ->
                ps.setString(1, email)
                ps.executeQuery().use { rs ->
                    if (rs.next()) rs.toUser() else null
                }
            }
        }
    }

    override fun findById(id: UUID): User? {
        val sql = "SELECT * FROM users WHERE id = ?"
        return dataSource.connection.use { conn ->
            conn.prepareStatement(sql).use { ps ->
                ps.setObject(1, id)
                ps.executeQuery().use { rs ->
                    if (rs.next()) rs.toUser() else null
                }
            }
        }
    }

    private fun ResultSet.toUser() = User(
        id = getObject("id", UUID::class.java),
        name = getString("name"),
        email = getString("email"),
        passwordHash = getString("password_hash"),
        createdAt = getObject("created_at", OffsetDateTime::class.java).toInstant(),
        updatedAt = getObject("updated_at", OffsetDateTime::class.java).toInstant()
    )
}
