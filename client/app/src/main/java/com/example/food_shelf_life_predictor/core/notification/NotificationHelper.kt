package com.example.food_shelf_life_predictor.core.notification

import android.Manifest
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.example.food_shelf_life_predictor.MainActivity
import com.example.food_shelf_life_predictor.R
import com.example.food_shelf_life_predictor.features.inventory.FoodItem

object NotificationHelper {
    const val CHANNEL_ID = "expiry_reminder"
    private const val NOTIFICATION_ID = 1001
    private const val MAX_LINES = 5

    fun createChannel(context: Context) {
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Pengingat Kedaluwarsa",
            NotificationManager.IMPORTANCE_DEFAULT
        ).apply { description = "Pengingat makanan yang hampir atau sudah kedaluwarsa" }
        context.getSystemService(NotificationManager::class.java)
            .createNotificationChannel(channel)
    }

    /** False jika izin POST_NOTIFICATIONS belum diberikan (API 33+) atau notifikasi dimatikan di sistem. */
    fun canPost(context: Context): Boolean {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS)
            != PackageManager.PERMISSION_GRANTED
        ) return false
        return NotificationManagerCompat.from(context).areNotificationsEnabled()
    }

    fun cancelExpiryReminder(context: Context) {
        NotificationManagerCompat.from(context).cancel(NOTIFICATION_ID)
    }

    /** Daftar kosong berarti tidak ada lagi yang mendesak: notifikasi lama dibersihkan. */
    @SuppressLint("MissingPermission") // sudah dicek lewat canPost()
    fun showExpiryReminder(context: Context, foods: List<FoodItem>) {
        if (foods.isEmpty()) {
            cancelExpiryReminder(context)
            return
        }
        if (!canPost(context)) return
        createChannel(context)

        val sorted = foods.sortedBy { it.daysLeft }
        val title = reminderTitle(sorted)

        val inbox = NotificationCompat.InboxStyle().setBigContentTitle(title)
        sorted.take(MAX_LINES).forEach { inbox.addLine(reminderLine(it)) }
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
            .setContentText(reminderLine(sorted.first()))
            .setStyle(inbox)
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .build()

        NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, notification)
    }
}
