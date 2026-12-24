package com.storeat.config

import com.zaxxer.hikari.HikariConfig
import com.zaxxer.hikari.HikariDataSource
import io.ktor.server.application.*
import javax.sql.DataSource

fun Application.configureDatabase(): DataSource {
    val dbUser = System.getenv("DB_USER") ?: error("Environment variable DB_USER belum di set")
    val dbPassword = System.getenv()["DB_PASSWORD"]?: error("Environment variable DB_PASSWORD belum di set")

    val config = HikariConfig().apply {
        jdbcUrl = System.getenv("DB_URL") ?: "jdbc:postgresql://localhost:5432/storeatdb"
        username = dbUser
        password = dbPassword
        maximumPoolSize = 5
    }

    val dataSource = HikariDataSource(config)
    runSchema(dataSource)
    monitor.subscribe(ApplicationStopped) { dataSource.close() }
    log.info("Koneksi database siap")
    return dataSource
}

private fun runSchema(dataSource: DataSource) {
    val sql = object {}.javaClass.getResource("/db/schema.sql")!!.readText()
    dataSource.connection.use { connection ->
        connection.createStatement().use { it.execute(sql) }
    }
}