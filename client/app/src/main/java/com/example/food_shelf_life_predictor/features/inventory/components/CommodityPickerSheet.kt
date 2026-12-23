package com.example.food_shelf_life_predictor.features.inventory.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreen
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreenDark
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreenLight
import com.example.food_shelf_life_predictor.features.inventory.StorageLocation
import com.example.food_shelf_life_predictor.features.inventory.scan.FOOD_CLASSES

private fun StorageLocation.zoneName() = when (this) {
    StorageLocation.CHILLER -> "Chiller"
    StorageLocation.FREEZER -> "Freezer"
    StorageLocation.ROOM -> "Pantry"
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CommodityPickerSheet(onSelect: (String) -> Unit, onDismiss: () -> Unit) {
    var query by remember { mutableStateOf("") }
    val items = remember(query) {
        val q = query.trim()
        FOOD_CLASSES
            .filter { q.isEmpty() || it.key.contains(q, ignoreCase = true) || it.label.contains(q, ignoreCase = true) }
            .sortedBy { it.key }
    }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = Color.White
    ) {
        Column(Modifier.padding(horizontal = 16.dp).navigationBarsPadding()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Pilih 10 Kelas Komoditas Resmi", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    Text("Fallback manual saat server AI gangguan atau cahaya redup", style = MaterialTheme.typography.bodySmall)
                }
                IconButton(onClick = onDismiss) { Icon(Icons.Default.Close, "Tutup") }
            }
            Spacer(Modifier.height(12.dp))
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                singleLine = true,
                leadingIcon = { Icon(Icons.Default.Search, null) },
                placeholder = { Text("Cari 10 komoditas (Apple, Chicken, Beef, Tomato)", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                shape = RoundedCornerShape(16.dp),
                modifier = Modifier.fillMaxWidth()
            )
            Spacer(Modifier.height(12.dp))
            LazyColumn(
                modifier = Modifier.heightIn(max = 480.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                items(items, key = { it.key }) { fc ->
                    Card(
                        onClick = { onSelect(fc.key) },
                        shape = RoundedCornerShape(16.dp),
                        colors = CardDefaults.cardColors(containerColor = Color.White),
                        border = BorderStroke(1.dp, Color(0xFFE5E7EB))
                    ) {
                        Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(fc.key, fontWeight = FontWeight.Bold)
                                    Text(" (${fc.label})", style = MaterialTheme.typography.bodySmall)
                                }
                                val days = fc.shelfDays[fc.recommended]
                                Text(
                                    "${fc.category} • Rekomendasi ${fc.recommended.zoneName()} ($days Hari)",
                                    style = MaterialTheme.typography.bodySmall
                                )
                            }
                            Surface(shape = RoundedCornerShape(8.dp), color = BrandGreenLight) {
                                Text(
                                    "Pilih",
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                                    style = MaterialTheme.typography.labelMedium,
                                    color = BrandGreenDark,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                        }
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
        }
    }
}
