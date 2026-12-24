package com.storeat.repository

import com.storeat.model.Food
import com.storeat.model.FoodPage
import com.storeat.model.FoodQuery
import com.storeat.model.StorageZone
import java.math.BigDecimal
import java.sql.ResultSet
import java.sql.Types
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.util.UUID
import javax.sql.DataSource

class JdbcFoodRepository (private val dataSource: DataSource): FoodRepository {

    override fun insert(food: Food): Food{
        val sql ="""
            INSERT INTO foods (id, name, storage_location, storage_date, freshness_score,
                               estimated_days_left, expiry_date, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """.trimIndent()

        dataSource.connection.use {conn->
            conn.prepareStatement(sql).use {ps->
                ps.setObject(1, food.id)
                ps.setString(2, food.name)
                ps.setString(3, food.storageLocation.value)
                ps.setObject(4, food.storageDate)
                if (food.freshnessScore == null) {
                    ps.setNull(5, Types.DECIMAL)
                }
                else{
                    ps.setBigDecimal(5, BigDecimal.valueOf(food.freshnessScore))
                }
                ps.setInt(6, food.estimatedDaysLeft)
                ps.setObject(7, food.expiryDate)
                ps.setObject(8, food.createdAt.atOffset(ZoneOffset.UTC))
                ps.setObject(9, food.updatedAt.atOffset(ZoneOffset.UTC))
                ps.executeUpdate()
            }
        }
        return food
    }

    override fun findById(id: UUID): Food? {
        val sql = "SELECT * FROM foods WHERE id = ?"

        return dataSource.connection.use { conn->
            conn.prepareStatement(sql).use { ps->
                ps.setObject(1,id)
                ps.executeQuery().use { rs->
                    if(rs.next()) rs.toFood() else null
                }
            }
        }
    }

    override fun findAll(query: FoodQuery): FoodPage {
        val conditions = mutableListOf<String>()
        val params = mutableListOf<Any>()

        query.storageLocation?.let {conditions += "storage_location = ?"; params += it.value}
        query.expiryFrom?.let {conditions += "expiry_date >= ?"; params += it}
        query.expiryTo?.let {conditions += "expiry_date <= ?"; params += it}

        val where = if (conditions.isEmpty()) "" else "WHERE " + conditions.joinToString(" AND ")

        return dataSource.connection.use {conn ->
            val total = conn.prepareStatement("SELECT COUNT(*) FROM foods $where").use {ps ->
                params.forEachIndexed { i, p -> ps.setObject(i+1,p)}
                ps.executeQuery().use {rs -> rs.next(); rs.getLong(1)}
            }

            val sql = "SELECT * FROM foods $where ORDER BY expiry_date ASC, created_at ASC, id ASC LIMIT ? OFFSET ?"
            val items = conn.prepareStatement(sql).use { ps->
                params.forEachIndexed { i, p ->  ps.setObject(i + 1, p)}
                ps.setInt(params.size + 1, query.limit)
                ps.setLong(params.size + 2, query.offset)
                ps.executeQuery().use {rs ->
                    buildList { while(rs.next()) add(rs.toFood())}
                }
            }
            FoodPage(items,total)
        }
    }

    override fun update(food: Food): Boolean {
        val sql = """
            UPDATE foods
            SET name = ?, storage_location = ?, estimated_days_left = ?,
                expiry_date = ?, updated_at = ?
            WHERE id = ?
        """.trimIndent()

        return dataSource.connection.use{conn ->
            conn.prepareStatement(sql).use{ps ->
                ps.setString(1, food.name)
                ps.setString(2, food.storageLocation.value)
                ps.setInt(3, food.estimatedDaysLeft)
                ps.setObject(4, food.expiryDate)
                ps.setObject(5, food.updatedAt.atOffset(ZoneOffset.UTC))
                ps.setObject(6, food.id)
                ps.executeUpdate() > 0
            }
        }
    }

    override fun delete(id: UUID): Boolean {
        val sql = "DELETE FROM foods WHERE id = ?"
        return dataSource.connection.use { conn ->
            conn.prepareStatement(sql).use { ps ->
                ps.setObject(1, id)
                ps.executeUpdate() > 0
            }
        }
    }

    private fun ResultSet.toFood() = Food(
        id = getObject("id", UUID::class.java),
        name = getString("name"),
        storageLocation = StorageZone.fromValue(getString("storage_location"))!!,
        storageDate = getObject("storage_date", LocalDate::class.java),
        freshnessScore = getBigDecimal("freshness_score")?.toDouble(),
        estimatedDaysLeft = getInt("estimated_days_left"),
        expiryDate = getObject("expiry_date", LocalDate::class.java),
        createdAt = getObject("created_at", OffsetDateTime::class.java).toInstant(),
        updatedAt = getObject("updated_at", OffsetDateTime::class.java).toInstant()
    )
}