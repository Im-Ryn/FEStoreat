package com.storeat.repository

import com.storeat.model.ShelfLife
import javax.sql.DataSource

class JdbcShelfLifeRuleRepository (private val dataSource: DataSource) : ShelfLifeRuleRepository {

    override fun find(foodName: String): ShelfLife? {
        val sql = "SELECT freezer_days, chiller_days, pantry_days FROM shelf_life_rules WHERE food_name = ?"
        return dataSource.connection.use { conn ->
            conn.prepareStatement(sql).use{ ps ->
                ps.setString(1, foodName.trim().lowercase())
                ps.executeQuery().use {rs ->
                    if(rs.next()){
                        ShelfLife(
                            freezer = rs.getInt("freezer_days"),
                            chiller = rs.getInt("chiller_days"),
                            pantry = rs.getInt("pantry_days")
                        )
                    }else null
                }
            }
        }
    }
}