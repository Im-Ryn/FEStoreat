package com.example.food_shelf_life_predictor.core.notification

import android.content.Context
import androidx.core.content.edit
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import com.example.food_shelf_life_predictor.core.network.ApiConfig
import java.time.Duration
import java.time.LocalDateTime
import java.util.concurrent.TimeUnit

object ReminderScheduler {
    private const val WORK_NAME = "expiry_reminder_daily"
    private const val PREFS = "reminder_prefs"
    private const val KEY_ENABLED = "enabled"
    private const val KEY_HOUR = "hour"
    private const val KEY_MINUTE = "minute"
    private const val WORK_NAME_NOW = "expiry_reminder_now"

    data class Settings(val enabled: Boolean, val hour: Int, val minute: Int)

    fun load(context: Context): Settings {
        val p = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return Settings(
            enabled = p.getBoolean(KEY_ENABLED, true),
            hour = p.getInt(KEY_HOUR, 7),
            minute = p.getInt(KEY_MINUTE, 0)
        )
    }

    /** Dipanggil saat user menyimpan pengaturan. Jadwal lama diganti. */
    fun save(context: Context, enabled: Boolean, hour: Int, minute: Int) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit {
            putBoolean(KEY_ENABLED, enabled)
            putInt(KEY_HOUR, hour)
            putInt(KEY_MINUTE, minute)
        }
        schedule(context, Settings(enabled, hour, minute), replace = true)
    }

    fun ensureScheduled(context: Context) {
        schedule(context, load(context), replace = false)
    }

    fun runNow(context: Context) {
        WorkManager.getInstance(context).enqueueUniqueWork(
            WORK_NAME_NOW,
            ExistingWorkPolicy.REPLACE,
            OneTimeWorkRequestBuilder<ExpiryReminderWorker>().build()
        )
    }


    private fun schedule(context: Context, s: Settings, replace: Boolean) {
        val workManager = WorkManager.getInstance(context)
        if (!s.enabled) {
            workManager.cancelUniqueWork(WORK_NAME)
            return
        }
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(
                if (ApiConfig.USE_MOCK) NetworkType.NOT_REQUIRED else NetworkType.CONNECTED
            )
            .build()

        val request = PeriodicWorkRequestBuilder<ExpiryReminderWorker>(1, TimeUnit.DAYS)
            .setInitialDelay(millisUntil(s.hour, s.minute), TimeUnit.MILLISECONDS)
            .setConstraints(constraints)
            .build()

        workManager.enqueueUniquePeriodicWork(
            WORK_NAME,
            if (replace) ExistingPeriodicWorkPolicy.CANCEL_AND_REENQUEUE
            else ExistingPeriodicWorkPolicy.KEEP,
            request
        )
    }


    internal fun millisUntil(hour: Int, minute: Int, now: LocalDateTime = LocalDateTime.now()): Long {
        var next = now.toLocalDate().atTime(hour, minute)
        if (!next.isAfter(now)) next = next.plusDays(1)
        return Duration.between(now, next).toMillis()
    }

}
