package com.example.food_shelf_life_predictor

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import com.example.food_shelf_life_predictor.core.ui.theme.FoodshelflifepredictorTheme
import com.example.food_shelf_life_predictor.features.inventory.InventoryScreen
import com.example.food_shelf_life_predictor.navigation.AppRoot
import com.example.food_shelf_life_predictor.core.notification.NotificationHelper
import com.example.food_shelf_life_predictor.core.notification.ReminderScheduler
import androidx.activity.SystemBarStyle


class MainActivity : ComponentActivity() {
    // true saat aplikasi dibuka dari notifikasi pengingat
    private val openNotifications = mutableStateOf(false)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        NotificationHelper.createChannel(this)
        ReminderScheduler.ensureScheduled(this)
        if (savedInstanceState == null) {
            openNotifications.value =
                intent.getBooleanExtra(NotificationHelper.EXTRA_OPEN_NOTIFICATIONS, false)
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

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (intent.getBooleanExtra(NotificationHelper.EXTRA_OPEN_NOTIFICATIONS, false)) {
            openNotifications.value = true
        }
    }
}


