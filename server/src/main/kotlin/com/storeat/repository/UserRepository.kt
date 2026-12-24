package com.storeat.repository

import com.storeat.model.User
import java.util.UUID

interface UserRepository {
    fun insert(user: User): User
    fun findByEmail(email: String): User?
    fun findById(id: UUID): User?
}
