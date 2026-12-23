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
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import coil.compose.AsyncImage
import com.example.food_shelf_life_predictor.core.ui.theme.*
import com.example.food_shelf_life_predictor.features.inventory.StorageLocation
import com.example.food_shelf_life_predictor.features.inventory.scan.*
import java.io.File
import java.util.Locale

private fun fmt(score: Double) = "%.2f".format(Locale.US, score)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PredictionResultSheet(
    state: ScanState.Result,
    onFoodChange: (String) -> Unit,
    onLocationChange: (StorageLocation) -> Unit,
    onSave: () -> Unit,
    onRetake: () -> Unit,
    onDismiss: () -> Unit
) {
    val p = state.prediction
    val spoiled = state.spoiled                 // Gerbang 1
    val unsure = state.unsure && !spoiled       // Gerbang 2 (gerbang 1 menang)
    val needsPick = state.foodKey == null

    var showSpoiledDialog by remember { mutableStateOf(spoiled) }
    var showPicker by remember { mutableStateOf(state.manual && needsPick) }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = Color.White
    ) {
        Column(
            Modifier
                .padding(horizontal = 16.dp)
                .navigationBarsPadding()
        ) {
            Column(
                Modifier
                    .weight(1f, fill = false)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            if (unsure) "Bantu Kenali Bahan Ini" else "Konfirmasi Bahan Segar",
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.Bold
                        )
                        Text(
                            if (unsure) "AI kurang yakin • Pilih manual 10 komoditas atau foto ulang"
                            else "Koreksi komoditas (10 kelas resmi) & cek kelayakan simpan AI",
                            style = MaterialTheme.typography.bodySmall
                        )
                    }
                    if (!state.manual) ConfidenceChip(p.confidence)
                }

                if (unsure && !state.manual) {
                    UnsureBanner(onPickManual = { showPicker = true }, onRetake = onRetake)
                }

                Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    AsyncImage(
                        model = File(state.photoPath),
                        contentDescription = "Foto bahan",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.size(80.dp).clip(RoundedCornerShape(12.dp))
                    )
                    CommodityField(
                        selectedKey = state.foodKey,
                        highlight = unsure && needsPick,
                        onClick = { showPicker = true },
                        modifier = Modifier.weight(1f)
                    )
                }

                if (spoiled) SpoiledBanner(p.freshnessScore) { showSpoiledDialog = true }
                else if (!state.manual) FreshnessCard(p.freshnessScore)

                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "Pilih Zona Penyimpanan Kulkas",
                        modifier = Modifier.weight(1f),
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold
                    )
                    Text(
                        if (spoiled) "Terkunci (< 0.30)" else "1-Tap Pilihan Suhu",
                        style = MaterialTheme.typography.labelSmall,
                        color = if (spoiled) UrgentRed else Color.Gray
                    )
                }
                val order = listOf(StorageLocation.CHILLER, StorageLocation.FREEZER, StorageLocation.ROOM)
                order.forEach { location ->
                    val days = p.storageRecommendations
                        .firstOrNull { StorageLocation.fromApi(it.storageLocation) == location }
                        ?.estimatedDaysLeft
                    if (days != null) {
                        ZoneOption(location, days, state.location == location, enabled = !spoiled) {
                            onLocationChange(location)
                        }
                    }
                }
            }

            state.errorMessage?.let {
                Text(
                    it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.padding(top = 8.dp)
                )
            }

            when {
                spoiled -> HintRow(Icons.Default.Lock, "Prioritas #1: Dikunci otomatis karena is_spoiled / freshness_score < 0.30", UrgentRed)
                needsPick -> HintRow(Icons.Default.Info, "Pilih 1 dari 10 komoditas resmi dulu untuk menyimpan", WarningYellow)
            }

            Button(
                onClick = onSave,
                enabled = state.canSave,
                colors = ButtonDefaults.buttonColors(containerColor = BrandGreen),
                modifier = Modifier.fillMaxWidth().height(52.dp)
            ) {
                when {
                    state.saving -> CircularProgressIndicator(Modifier.size(20.dp), color = Color.White, strokeWidth = 2.dp)
                    spoiled -> {
                        Icon(Icons.Default.Lock, null, Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Simpan Terkunci (Bahan Tidak Layak)")
                    }
                    needsPick -> Text("Pilih Komoditas Dulu untuk Simpan")
                    else -> Text("Simpan ke Kulkas")
                }
            }
            // Banner "AI kurang yakin" sudah punya tombol Foto Ulang sendiri.
            if (!(unsure && !state.manual)) {
                OutlinedButton(onClick = onRetake, modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
                    Text("Foto Ulang")
                }
            } else {
                Spacer(Modifier.height(12.dp))
            }
        }
    }

    if (showPicker) {
        CommodityPickerSheet(
            onSelect = { onFoodChange(it); showPicker = false },
            onDismiss = { showPicker = false }
        )
    }

    if (showSpoiledDialog) {
        SpoiledDialog(
            foodName = foodClassFor(p.detectedFood)?.key ?: "bahan ini",
            score = p.freshnessScore,
            onRetake = { showSpoiledDialog = false; onRetake() },
            onViewForm = { showSpoiledDialog = false }
        )
    }
}

@Composable
private fun ConfidenceChip(confidence: Double) {
    val low = confidence < CONFIDENCE_THRESHOLD
    val color = if (low) WarningYellow else BrandGreen
    Surface(
        shape = RoundedCornerShape(50),
        color = color.copy(alpha = 0.12f),
        border = BorderStroke(1.dp, color.copy(alpha = 0.4f))
    ) {
        Text(
            "${(confidence * 100).toInt()}% Yakin${if (low) " (< 0.60)" else ""}",
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
            style = MaterialTheme.typography.labelMedium,
            color = color,
            fontWeight = FontWeight.Bold
        )
    }
}

@Composable
private fun UnsureBanner(onPickManual: () -> Unit, onRetake: () -> Unit) {
    Card(
        colors = CardDefaults.cardColors(containerColor = Color(0xFFFFF8E7)),
        border = BorderStroke(1.dp, WarningYellow.copy(alpha = 0.5f)),
        shape = RoundedCornerShape(16.dp)
    ) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(
                    Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(WarningYellow),
                    contentAlignment = Alignment.Center
                ) { Icon(Icons.Default.Info, null, tint = Color.White) }
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        "AI KURANG YAKIN (CONFIDENCE < 0.60)",
                        style = MaterialTheme.typography.labelSmall, color = WarningYellow, fontWeight = FontWeight.Bold
                    )
                    Text("Makanan kurang dikenali, bantu pilih jenisnya ya", fontWeight = FontWeight.Bold)
                    Text(
                        "Coba foto ulang lebih dekat & terang, atau langsung pilih manual dari 10 komoditas resmi.",
                        style = MaterialTheme.typography.bodySmall
                    )
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = onPickManual,
                    colors = ButtonDefaults.buttonColors(containerColor = BrandGreen),
                    modifier = Modifier.weight(1f)
                ) {
                    Icon(Icons.Default.Tune, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Pilih Manual")
                }
                OutlinedButton(onClick = onRetake, modifier = Modifier.weight(1f)) {
                    Icon(Icons.Default.CameraAlt, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Foto Ulang")
                }
            }
        }
    }
}

@Composable
private fun SpoiledBanner(score: Double, onDetail: () -> Unit) {
    Card(
        colors = CardDefaults.cardColors(containerColor = Color(0xFFFEF2F2)),
        border = BorderStroke(1.dp, UrgentRed.copy(alpha = 0.4f)),
        shape = RoundedCornerShape(16.dp)
    ) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(
                Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(UrgentRed),
                contentAlignment = Alignment.Center
            ) { Icon(Icons.Default.ErrorOutline, null, tint = Color.White) }
            Column(Modifier.weight(1f)) {
                Text(
                    "PRIORITAS #1 • KEAMANAN PANGAN AI",
                    style = MaterialTheme.typography.labelSmall, color = UrgentRed, fontWeight = FontWeight.Bold
                )
                Text("Bahan Busuk / Tidak Layak Simpan (Score: ${fmt(score)})", fontWeight = FontWeight.Bold, color = UrgentRed)
            }
            OutlinedButton(
                onClick = onDetail,
                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
            ) { Text("Detail Pop-up", style = MaterialTheme.typography.labelSmall, color = UrgentRed) }
        }
    }
}

@Composable
private fun SpoiledDialog(foodName: String, score: Double, onRetake: () -> Unit, onViewForm: () -> Unit) {
    Dialog(onDismissRequest = onViewForm) {
        Card(
            shape = RoundedCornerShape(28.dp),
            colors = CardDefaults.cardColors(containerColor = Color.White)
        ) {
            Column(
                Modifier.padding(24.dp).fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Box(
                    Modifier.size(56.dp).clip(RoundedCornerShape(16.dp)).background(UrgentRed.copy(alpha = 0.12f)),
                    contentAlignment = Alignment.Center
                ) { Icon(Icons.Default.ErrorOutline, null, tint = UrgentRed) }
                Surface(
                    shape = RoundedCornerShape(50),
                    color = UrgentRed.copy(alpha = 0.08f),
                    border = BorderStroke(1.dp, UrgentRed.copy(alpha = 0.4f))
                ) {
                    Text(
                        "is_spoiled = true • freshness_score: ${fmt(score)} (< 0.30)",
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                        style = MaterialTheme.typography.labelSmall,
                        color = UrgentRed,
                        fontWeight = FontWeight.Bold,
                        textAlign = TextAlign.Center
                    )
                }
                Text("Bahan Busuk / Tidak Layak Simpan", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                Text(
                    buildAnnotatedString {
                        append("AI mendeteksi kondisi fisik ")
                        withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append(foodName) }
                        append(" berada di bawah ambang kelayakan simpan (< 0.30). Pemeriksaan keamanan pangan ini selalu diprioritaskan lebih dulu sebelum koreksi manual.")
                    },
                    style = MaterialTheme.typography.bodyMedium,
                    textAlign = TextAlign.Center
                )
                Surface(shape = RoundedCornerShape(12.dp), color = Color(0xFFF3F4F6)) {
                    Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("Status Tombol Simpan", Modifier.weight(1f), style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                        Icon(Icons.Default.Lock, null, Modifier.size(14.dp), tint = UrgentRed)
                        Spacer(Modifier.width(4.dp))
                        Text("Terkunci Otomatis", style = MaterialTheme.typography.labelMedium, color = UrgentRed, fontWeight = FontWeight.Bold)
                    }
                }
                Button(
                    onClick = onRetake,
                    colors = ButtonDefaults.buttonColors(containerColor = UrgentRed),
                    modifier = Modifier.fillMaxWidth().height(52.dp)
                ) {
                    Icon(Icons.Default.CameraAlt, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(8.dp))
                    Text("Foto Ulang Bahan Lain", fontWeight = FontWeight.Bold)
                }
                OutlinedButton(onClick = onViewForm, modifier = Modifier.fillMaxWidth().height(48.dp)) {
                    Text("Lihat Form Terkunci")
                }
            }
        }
    }
}

@Composable
private fun CommodityField(selectedKey: String?, highlight: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val borderColor = if (highlight) WarningYellow else Color(0xFFD1D5DB)
    Column(modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(Modifier.fillMaxWidth()) {
            Text(
                if (highlight) "Pilih Manual (10 Komoditas Resmi)" else "Koreksi Komoditas (10 Kelas Resmi)",
                modifier = Modifier.weight(1f),
                style = MaterialTheme.typography.labelSmall,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            if (highlight) Text("Wajib pilih", style = MaterialTheme.typography.labelSmall, color = BrandGreen, fontWeight = FontWeight.Bold)
        }
        Card(
            onClick = onClick,
            shape = RoundedCornerShape(12.dp),
            colors = CardDefaults.cardColors(containerColor = Color.White),
            border = BorderStroke(if (highlight) 2.dp else 1.dp, borderColor)
        ) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    selectedKey?.let { "$it (${labelFor(it)})" } ?: "Pilih 1 dari 10 Komoditas...",
                    modifier = Modifier.weight(1f),
                    fontWeight = if (selectedKey != null) FontWeight.Bold else FontWeight.Normal,
                    color = if (selectedKey != null) Color.Unspecified else WarningYellow,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Icon(Icons.Default.ArrowDropDown, null)
            }
        }
    }
}

@Composable
private fun HintRow(icon: androidx.compose.ui.graphics.vector.ImageVector, text: String, color: Color) {
    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, Modifier.size(14.dp), tint = color)
        Spacer(Modifier.width(6.dp))
        Text(text, style = MaterialTheme.typography.labelSmall, color = color, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun FreshnessCard(score: Double) {
    val (label, color, verdict) = when {
        score >= 0.70 -> Triple("Segar", SafeGreen, "Layak Simpan")
        score >= FRESHNESS_THRESHOLD -> Triple("Cukup Segar", WarningYellow, "Layak Simpan")
        else -> Triple("Tidak Segar", UrgentRed, "Tidak Layak")
    }
    Card(
        colors = CardDefaults.cardColors(containerColor = color.copy(alpha = 0.1f)),
        border = BorderStroke(1.dp, color.copy(alpha = 0.4f)),
        shape = RoundedCornerShape(16.dp)
    ) {
        Row(Modifier.padding(12.dp).fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("ANALISIS KESEGARAN VISUAL AI", style = MaterialTheme.typography.labelSmall, color = color, fontWeight = FontWeight.Bold)
                Text("Status: $label (${fmt(score)})", fontWeight = FontWeight.SemiBold)
            }
            Text(verdict, color = color, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.labelLarge)
        }
    }
}

@Composable
private fun ZoneOption(location: StorageLocation, days: Int, selected: Boolean, enabled: Boolean, onClick: () -> Unit) {
    val (title, icon) = when (location) {
        StorageLocation.CHILLER -> "Chiller (0–4°C)" to Icons.Default.Kitchen
        StorageLocation.FREEZER -> "Freezer (≤ -18°C)" to Icons.Default.AcUnit
        StorageLocation.ROOM -> "Pantry (Rak Kering • 20–25°C)" to Icons.Default.Inventory2
    }
    Card(
        onClick = onClick,
        enabled = enabled,
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = if (selected) BrandGreenLight.copy(alpha = 0.5f) else Color.White),
        border = BorderStroke(if (selected) 2.dp else 1.dp, if (selected) BrandGreen else Color(0xFFE5E7EB))
    ) {
        Row(Modifier.padding(12.dp).fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, tint = if (enabled) BrandGreen else Color.Gray)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(title, fontWeight = FontWeight.Bold)
                Text("Estimasi AI: Tahan s.d $days Hari", style = MaterialTheme.typography.bodySmall)
            }
            RadioButton(selected = selected, onClick = onClick, enabled = enabled)
        }
    }
}
