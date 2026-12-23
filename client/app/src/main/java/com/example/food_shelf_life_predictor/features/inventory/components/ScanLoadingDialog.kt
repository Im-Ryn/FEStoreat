package com.example.food_shelf_life_predictor.features.inventory.components

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreen
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreenDark
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreenLight
import java.io.File
import java.util.Locale

@Composable
fun ScanLoadingDialog(photoPath: String, onCancel: () -> Unit) {
    val sizeMb = remember(photoPath) { File(photoPath).length() / (1024.0 * 1024.0) }
    Dialog(
        onDismissRequest = {},
        properties = DialogProperties(dismissOnBackPress = false, dismissOnClickOutside = false)
    ) {
        Card(
            shape = RoundedCornerShape(28.dp),
            colors = CardDefaults.cardColors(containerColor = Color.White)
        ) {
            Column(
                modifier = Modifier.padding(24.dp).fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                CircularProgressIndicator(color = BrandGreen)
                Surface(shape = RoundedCornerShape(50), color = BrandGreenLight) {
                    Text(
                        "AI VISION INFERENCE",
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                        style = MaterialTheme.typography.labelSmall,
                        color = BrandGreenDark,
                        fontWeight = FontWeight.Bold
                    )
                }
                Text("Memindai Bahan Makanan...", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text(
                    "Menganalisis 10 kelas komoditas resmi & menghitung freshness_score citra.",
                    style = MaterialTheme.typography.bodySmall,
                    textAlign = TextAlign.Center
                )
                LinearProgressIndicator(color = BrandGreen, modifier = Modifier.fillMaxWidth())
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(
                        "Ukuran Citra: ${"%.1f".format(Locale.US, sizeMb)} MB (≤ 5 MB)",
                        style = MaterialTheme.typography.labelSmall
                    )
                    Text("Mohon tunggu", style = MaterialTheme.typography.labelSmall, color = BrandGreenDark)
                }
                OutlinedButton(onClick = onCancel, modifier = Modifier.fillMaxWidth()) {
                    Text("Batalkan Pemindaian")
                }
            }
        }
    }
}
