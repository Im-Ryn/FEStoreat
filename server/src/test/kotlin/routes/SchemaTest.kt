package routes

import java.sql.SQLException
import java.util.UUID
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class SchemaTest {

    @Test
    fun `schema sql is idempotent and seeds 10 integer shelf life rules`() {
        applySchema()
        applySchema()

        testConnection().use { conn ->
            conn.createStatement().use { st ->
                st.executeQuery("SELECT COUNT(*) FROM shelf_life_rules").use { rs ->
                    rs.next()
                    assertEquals(10, rs.getInt(1))
                }
                st.executeQuery(
                    "SELECT freezer_days, chiller_days, pantry_days FROM shelf_life_rules WHERE food_name = 'chicken'"
                ).use { rs ->
                    rs.next()
                    assertEquals(270, rs.getInt("freezer_days"))
                    assertEquals(1, rs.getInt("chiller_days"))
                    assertEquals(0, rs.getInt("pantry_days"))
                }
            }
        }
    }

    @Test
    fun `foods table rejects unsupported commodity names`() {
        applySchema()

        val ex = assertFailsWith<SQLException> {
            testConnection().use { conn ->
                conn.prepareStatement(
                    """
                    INSERT INTO foods (id, name, storage_location, storage_date, freshness_score,
                                       estimated_days_left, expiry_date, created_at, updated_at)
                    VALUES (?, 'Egg', 'chiller', CURRENT_DATE, 0.85, 7, CURRENT_DATE + 7, NOW(), NOW())
                    """.trimIndent()
                ).use { ps ->
                    ps.setObject(1, UUID.randomUUID())
                    ps.executeUpdate()
                }
            }
        }
        assertEquals("23514", ex.sqlState)
        assertTrue(ex.message.orEmpty().contains("foods_name_allowed_check"))
    }

    @Test
    fun `users table enforces case-insensitive unique email index`() {
        cleanUsers()

        testConnection().use { conn ->
            conn.prepareStatement(
                "INSERT INTO users (id, name, email, password_hash) VALUES (?, 'Budi', 'Budi@Storeat.id', 'hash1')"
            ).use { ps ->
                ps.setObject(1, UUID.randomUUID())
                ps.executeUpdate()
            }
        }

        val ex = assertFailsWith<SQLException> {
            testConnection().use { conn ->
                conn.prepareStatement(
                    "INSERT INTO users (id, name, email, password_hash) VALUES (?, 'Budi 2', 'budi@storeat.id', 'hash2')"
                ).use { ps ->
                    ps.setObject(1, UUID.randomUUID())
                    ps.executeUpdate()
                }
            }
        }
        assertEquals("23505", ex.sqlState)
        assertTrue(ex.message.orEmpty().contains("idx_users_email_lower"))
    }

    @Test
    fun `foods table allows free name when freshness score is null`() {
        cleanFoods()

        val inserted = testConnection().use { conn ->
            conn.prepareStatement(
                """
                INSERT INTO foods (id, name, storage_location, storage_date, freshness_score,
                                   estimated_days_left, expiry_date, created_at, updated_at)
                VALUES (?, 'Susu UHT', 'chiller', CURRENT_DATE, NULL, 7, CURRENT_DATE + 7, NOW(), NOW())
                """.trimIndent()
            ).use { ps ->
                ps.setObject(1, UUID.randomUUID())
                ps.executeUpdate()
            }
        }
        assertEquals(1, inserted)
    }
}
