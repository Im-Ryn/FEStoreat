package com.example.food_shelf_life_predictor.core.storage

import android.content.Context
import androidx.core.content.edit
import java.io.File

/** Menyimpan pemetaan id makanan -> nama file foto lokal, supaya foto tetap terhubung setelah refresh atau restart. */
object PhotoIndex {
    private const val PREFS = "food_photo_index"
    private const val PHOTO_DIR = "food_photos"   // harus sama dengan folder di ImageStorage

    private fun prefs(context: Context) =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun put(context: Context, foodId: String, photoPath: String) {
        prefs(context).edit { putString(foodId, File(photoPath).name) }
    }

    /** Path foto, atau null jika belum ada pemetaan atau filenya sudah hilang. */
    fun get(context: Context, foodId: String): String? {
        val name = prefs(context).getString(foodId, null) ?: return null
        val file = File(File(context.filesDir, PHOTO_DIR), name)
        return if (file.exists()) file.absolutePath else null
    }

    fun remove(context: Context, foodId: String) {
        prefs(context).edit { remove(foodId) }
    }
}
