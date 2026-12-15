package com.example.food_shelf_life_predictor.core.notification

import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.example.food_shelf_life_predictor.MainActivity
import com.example.food_shelf_life_predictor.R
import com.example.food_shelf_life_predictor.features.inventory.FoodItem
import com.example.food_shelf_life_predictor.features.inventory.FoodStatus

object NotificationHelper {
    const val CHANNEL_ID = "expiry_reminder"
    private const val NOTIFICATION_ID = 1001
    private const val MAX_LINES = 5

    /** Aman dipanggil berulang. minSdk 26, jadi channel selalu didukung. */
    fun createChannel(context: Context) {
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Pengingat Kedaluwarsa",
            NotificationManager.IMPORTANCE_DEFAULT
        ).apply { description = "Pengingat makanan yang hampir atau sudah kedaluwarsa" }
        context.getSystemService(NotificationManager::class.java)
            .createNotificationChannel(channel)
    }

    /** False jika izin POST_NOTIFICATIONS ditolak (Android 13+) atau notifikasi dimatikan user. */
    fun canPost(context: Context): Boolean =
        NotificationManagerCompat.from(context).areNotificationsEnabled()

    @SuppressLint("MissingPermission") // sudah dicek lewat canPost()
    fun showExpiryReminder(context: Context, foods: List<FoodItem>) {
        if (foods.isEmpty() || !canPost(context)) return
        createChannel(context)

        val sorted = foods.sortedBy { it.daysLeft }
        val expired = sorted.count { it.status == FoodStatus.EXPIRED }
        val soon = sorted.size - expired
        val title = when {
            expired > 0 && soon > 0 -> "$expired kedaluwarsa, $soon hampir kedaluwarsa"
            expired > 0 -> "$expired makanan sudah kedaluwarsa"
            else -> "$soon makanan hampir kedaluwarsa"
        }

        val inbox = NotificationCompat.InboxStyle().setBigContentTitle(title)
        sorted.take(MAX_LINES).forEach { inbox.addLine(line(it)) }
        if (sorted.size > MAX_LINES) inbox.setSummaryText("+${sorted.size - MAX_LINES} lainnya")

        val intent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pendingIntent = PendingIntent.getActivity(
            context, 0, intent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )

        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(title)
            .setContentText(line(sorted.first()))
            .setStyle(inbox)
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .build()

        NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, notification)
    }

    private fun line(item: FoodItem): String {
        val where = item.storageLocation.label
        return if (item.daysLeft <= 0) "${item.name} ($where): sudah kedaluwarsa"
        else "${item.name} ($where): sisa ${item.daysLeft} hari"
    }
}
