package com.example.food_shelf_life_predictor

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.mutableStateOf
import com.example.food_shelf_life_predictor.core.notification.NotificationHelper
import com.example.food_shelf_life_predictor.core.notification.ReminderScheduler
import com.example.food_shelf_life_predictor.core.ui.theme.FoodshelflifepredictorTheme
import com.example.food_shelf_life_predictor.navigation.AppRoot


class MainActivity : ComponentActivity() {
    // true saat aplikasi dibuka dari notifikasi pengingat
    private val openNotifications = mutableStateOf(false)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        NotificationHelper.createChannel(this)
        ReminderScheduler.ensureScheduled(this)
        // Peluncuran baru: baca dari intent. Setelah rotasi: pulihkan flag yang tersimpan,
        // supaya permintaan membuka notifikasi tidak hilang kalau layar diputar sebelum login.
        openNotifications.value = if (savedInstanceState == null) {
            intent.getBooleanExtra(NotificationHelper.EXTRA_OPEN_NOTIFICATIONS, false)
        } else {
            savedInstanceState.getBoolean(STATE_OPEN_NOTIFICATIONS, false)
        }
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(
                android.graphics.Color.TRANSPARENT,
                android.graphics.Color.TRANSPARENT
            ),
            navigationBarStyle = SystemBarStyle.light(
                android.graphics.Color.TRANSPARENT,
                android.graphics.Color.TRANSPARENT
            )
        )
        setContent {
            FoodshelflifepredictorTheme {
                AppRoot(
                    openNotifications = openNotifications.value,
                    onNotificationsOpened = { openNotifications.value = false }
                )
            }
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean(STATE_OPEN_NOTIFICATIONS, openNotifications.value)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (intent.getBooleanExtra(NotificationHelper.EXTRA_OPEN_NOTIFICATIONS, false)) {
            openNotifications.value = true
        }
    }

    private companion object {
        const val STATE_OPEN_NOTIFICATIONS = "state_open_notifications"
    }
}
