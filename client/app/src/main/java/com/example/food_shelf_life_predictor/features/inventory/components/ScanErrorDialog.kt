package com.example.food_shelf_life_predictor.features.inventory.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreen
import com.example.food_shelf_life_predictor.core.ui.theme.UrgentRed
import com.example.food_shelf_life_predictor.core.ui.theme.WarningYellow
import com.example.food_shelf_life_predictor.features.inventory.scan.ScanError
import com.example.food_shelf_life_predictor.features.inventory.scan.ScanErrorKind

private data class ErrorUi(
    val icon: ImageVector,
    val tint: Color,
    val chip: String,
    val title: String,
    val body: String,
    val tip: String,
    val primary: String
)

private fun ScanError.toUi(): ErrorUi = when (kind) {
    ScanErrorKind.UNREACHABLE -> ErrorUi(
        Icons.Default.WifiOff, UrgentRed, "502 / 503 • Offline • Tidak Terjangkau",
        "Koneksi atau Server AI Sedang Gangguan",
        "Server Backend/ML sedang mati, tidak terjangkau, atau HP kamu lagi tidak tersambung ke internet.",
        "Cek Wi-Fi kosan atau kuota datamu dulu. Kalau lagi buru-buru, kamu tetap bisa pilih bahan secara manual.",
        "Coba Lagi"
    )
    ScanErrorKind.TIMEOUT -> ErrorUi(
        Icons.Default.Timer, UrgentRed, "HTTP 504 • Gateway Timeout",
        "Waktu Tunggu Pemindaian Habis (504)",
        "Koneksi jaringan melewati batas waktu tunggu saat menganalisis foto makananmu.",
        "Pastikan sinyal Wi-Fi atau seluler di kamar kos cukup stabil, lalu tekan Coba Lagi atau pilih manual.",
        "Coba Lagi"
    )
    ScanErrorKind.VALIDATION -> ErrorUi(
        Icons.Default.BrokenImage, WarningYellow, "HTTP 422 • VALIDATION_ERROR",
        "Data Foto Tidak Valid untuk Diproses",
        // Pesan dari server (error.message). Tidak pernah menampilkan JSON mentah.
        serverMessage?.takeIf { it.isNotBlank() }?.take(200)
            ?: "Payload atau berkas gambar yang dikirim tidak sesuai format validasi sistem sehingga belum bisa dianalisis AI.",
        "Coba foto ulang objek makanan dengan kamera utama, atau langsung pilih dari 10 komoditas resmi.",
        "Coba Lagi"
    )
    ScanErrorKind.FILE_INVALID -> ErrorUi(
        Icons.Default.ErrorOutline, WarningYellow, "413 • Format Salah • Maks. 5 MB",
        "Foto Terlalu Besar atau Format Salah",
        "Ukuran file melebihi batas 5 MB atau formatnya bukan JPG, JPEG, maupun PNG. Coba pakai foto yang lebih ringan ya.",
        "Tips anak kos: Foto langsung lewat kamera StorEat agar otomatis dikompresi ke format JPG di bawah 5 MB dan hemat kuota.",
        "Ambil Foto Ulang"
    )
    ScanErrorKind.UNKNOWN -> ErrorUi(
        Icons.Default.ErrorOutline, UrgentRed, "Terjadi Kesalahan",
        "Pemindaian Gagal",
        serverMessage?.takeIf { it.isNotBlank() }?.take(200) ?: "Terjadi kesalahan saat memindai foto. Coba lagi.",
        "Kalau masalah berlanjut, kamu tetap bisa pilih bahan secara manual.",
        "Coba Lagi"
    )
}

@Composable
fun ScanErrorDialog(
    error: ScanError,
    onRetry: () -> Unit,
    onRetake: () -> Unit,
    onManual: () -> Unit,
    onDismiss: () -> Unit
) {
    val ui = error.toUi()
    Dialog(onDismissRequest = onDismiss) {
        Card(
            shape = RoundedCornerShape(28.dp),
            colors = CardDefaults.cardColors(containerColor = Color.White)
        ) {
            Column(
                Modifier.padding(24.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
                    Box(
                        Modifier.size(56.dp).clip(RoundedCornerShape(16.dp)).background(ui.tint.copy(alpha = 0.12f)),
                        contentAlignment = Alignment.Center
                    ) { Icon(ui.icon, null, tint = ui.tint) }
                    Spacer(Modifier.weight(1f))
                    Surface(
                        shape = RoundedCornerShape(50),
                        color = ui.tint.copy(alpha = 0.10f),
                        border = BorderStroke(1.dp, ui.tint.copy(alpha = 0.4f))
                    ) {
                        Text(
                            ui.chip,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                            style = MaterialTheme.typography.labelSmall,
                            color = ui.tint,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
                Text(ui.title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                Text(ui.body, style = MaterialTheme.typography.bodyMedium)
                Surface(shape = RoundedCornerShape(12.dp), color = Color(0xFFF3F4F6)) {
                    Text(ui.tip, modifier = Modifier.padding(12.dp), style = MaterialTheme.typography.bodySmall)
                }
                Button(
                    onClick = if (error.kind == ScanErrorKind.FILE_INVALID) onRetake else onRetry,
                    colors = ButtonDefaults.buttonColors(containerColor = BrandGreen),
                    modifier = Modifier.fillMaxWidth().height(52.dp)
                ) {
                    Icon(Icons.Default.Refresh, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(ui.primary, fontWeight = FontWeight.Bold)
                }
                OutlinedButton(onClick = onManual, modifier = Modifier.fillMaxWidth().height(48.dp)) {
                    Text("Pilih Manual (10 Komoditas)")
                }
            }
        }
    }
}
