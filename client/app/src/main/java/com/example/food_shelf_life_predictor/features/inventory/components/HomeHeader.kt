package com.example.food_shelf_life_predictor.features.inventory.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Inventory2
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.food_shelf_life_predictor.core.notification.ATTENTION_MAX_DAYS
import com.example.food_shelf_life_predictor.core.notification.CRITICAL_MAX_DAYS
import com.example.food_shelf_life_predictor.core.ui.components.NotificationBell
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreen
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreenDark
import com.example.food_shelf_life_predictor.core.ui.theme.BrandGreenLight
import com.example.food_shelf_life_predictor.core.ui.theme.SafeGreen
import com.example.food_shelf_life_predictor.core.ui.theme.UrgentRed
import com.example.food_shelf_life_predictor.core.ui.theme.WarningYellow
import com.example.food_shelf_life_predictor.features.inventory.DEFAULT_PLACE_NAME
import com.example.food_shelf_life_predictor.features.inventory.StorageLocation

@Composable
fun HomeHeader(
    hasUnread: Boolean,
    onNotificationClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    Row(
        modifier = modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                "Halo, Anak Kost!",
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold
            )
            Text(
                "Kelola makananmu, hemat pengeluaran",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        NotificationBell(hasUnread = hasUnread, onClick = onNotificationClick)
    }
}

/** Kolom pencarian dan dropdown "Lokasi" (memilih lokasi simpan: Chiller, Freezer, Rak Kering). */
@Composable
fun HomeSearchRow(
    query: String,
    onQueryChange: (String) -> Unit,
    selectedLocation: StorageLocation?,
    onSelectLocation: (StorageLocation?) -> Unit,
    modifier: Modifier = Modifier
) {
    Row(
        modifier = modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        OutlinedTextField(
            value = query,
            onValueChange = onQueryChange,
            modifier = Modifier.weight(1f).height(48.dp),
            singleLine = true,
            shape = RoundedCornerShape(14.dp),
            textStyle = MaterialTheme.typography.bodyMedium,
            placeholder = {
                Text(
                    "Cari makanan (misal: telur, susu)",
                    style = MaterialTheme.typography.bodyMedium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            },
            leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
            trailingIcon = {
                Icon(
                    Icons.Default.Close,
                    contentDescription = "Hapus pencarian",
                    tint = Color.Gray,
                    modifier = Modifier
                        .size(18.dp)
                        .clickable { onQueryChange("") }
                )
            },
            colors = OutlinedTextFieldDefaults.colors(
                focusedContainerColor = Color.White,
                unfocusedContainerColor = Color.White,
                focusedBorderColor = BrandGreen,
                unfocusedBorderColor = Color(0xFFE5E7EB)
            )
        )
        LocationMenu(selected = selectedLocation, onSelect = onSelectLocation)
    }
}

@Composable
private fun LocationMenu(
    selected: StorageLocation?,
    onSelect: (StorageLocation?) -> Unit
) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        OutlinedButton(
            onClick = { expanded = true },
            modifier = Modifier.height(48.dp),
            shape = RoundedCornerShape(14.dp),
            border = BorderStroke(1.dp, BrandGreen),
            colors = ButtonDefaults.outlinedButtonColors(
                containerColor = BrandGreenLight.copy(alpha = 0.4f),
                contentColor = BrandGreenDark
            ),
            contentPadding = PaddingValues(horizontal = 12.dp)
        ) {
            Icon(Icons.Default.LocationOn, null, tint = BrandGreen, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(4.dp))
            Text(selected?.label ?: "Lokasi", fontWeight = FontWeight.Bold)
            Icon(Icons.Default.KeyboardArrowDown, null, modifier = Modifier.size(18.dp))
        }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            DropdownMenuItem(
                text = { Text("Semua lokasi") },
                onClick = { onSelect(null); expanded = false }
            )
            StorageLocation.entries.forEach { location ->
                DropdownMenuItem(
                    text = { Text(location.label) },
                    onClick = { onSelect(location); expanded = false }
                )
            }
        }
    }
}

/** Contoh: "Aktif: 📍 Kulkas Kost (4 Bahan Terpantau)". */
@Composable
fun ActivePlaceLine(total: Int, modifier: Modifier = Modifier) {
    Row(modifier = modifier, verticalAlignment = Alignment.CenterVertically) {
        Text(
            "Aktif:",
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        Spacer(Modifier.width(4.dp))
        Icon(Icons.Default.LocationOn, null, tint = BrandGreen, modifier = Modifier.size(14.dp))
        Spacer(Modifier.width(2.dp))
        Text(
            "$DEFAULT_PLACE_NAME ($total Bahan Terpantau)",
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.Bold
        )
    }
}

@Composable
fun SummaryCards(total: Int, urgent: Int, modifier: Modifier = Modifier) {
    Row(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        SummaryCard(
            modifier = Modifier.weight(1f),
            icon = Icons.Default.Inventory2,
            accent = BrandGreen,
            container = Color.White,
            border = BrandGreenLight,
            title = "Stok Tersimpan",
            value = "$total Bahan",
            valueColor = MaterialTheme.colorScheme.onSurface
        )
        SummaryCard(
            modifier = Modifier.weight(1f),
            icon = Icons.Default.Warning,
            accent = UrgentRed,
            container = Color(0xFFFEF2F2),
            border = Color(0xFFFECACA),
            title = "Prioritas Makan",
            value = "$urgent Segera Masak",
            valueColor = UrgentRed
        )
    }
}

@Composable
private fun SummaryCard(
    icon: ImageVector,
    accent: Color,
    container: Color,
    border: Color,
    title: String,
    value: String,
    valueColor: Color,
    modifier: Modifier = Modifier
) {
    Card(
        modifier = modifier,
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = container),
        border = BorderStroke(1.dp, border)
    ) {
        Row(
            modifier = Modifier.padding(12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(accent.copy(alpha = 0.15f)),
                contentAlignment = Alignment.Center
            ) {
                Icon(icon, contentDescription = null, tint = accent, modifier = Modifier.size(20.dp))
            }
            Spacer(Modifier.width(8.dp))
            Column {
                Text(
                    title,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Text(
                    value,
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Bold,
                    color = valueColor
                )
            }
        }
    }
}

@Composable
fun PriorityHeader(modifier: Modifier = Modifier) {
    Row(
        modifier = modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            "Urutan Prioritas (Eat Me First)",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            modifier = Modifier.weight(1f)
        )
        // Batas hari sama dengan warna kartu dan aturan pengingat (h = hari).
        LegendDot(UrgentRed, "≤${CRITICAL_MAX_DAYS}h")
        LegendDot(WarningYellow, "${CRITICAL_MAX_DAYS + 1}–${ATTENTION_MAX_DAYS}h")
        LegendDot(SafeGreen, ">${ATTENTION_MAX_DAYS}h")
    }
}

@Composable
private fun LegendDot(color: Color, label: String) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier.padding(start = 8.dp)
    ) {
        Box(Modifier.size(7.dp).clip(CircleShape).background(color))
        Spacer(Modifier.width(3.dp))
        Text(label, style = MaterialTheme.typography.labelSmall)
    }
}
