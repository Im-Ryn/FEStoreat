# 🥦 Aturan Acuan Masa Simpan Pangan (Food Shelf-Life Rules)

Dokumen ini merupakan basis data referensi resmi (*Single Source of Truth*) yang disinkronkan antara layanan **ML Inference (`ml/data/labels.json` pada Python FastAPI)** dan **Backend API (`server/` pada Kotlin Ktor)** untuk menentukan estimasi masa simpan serta ambang urgensi makanan.

---

## 📌 1. Prinsip & Batasan Ilmiah (Disclaimer)
1. **Acuan Standar:** Aturan durasi ini mengacu pada standar *USDA FoodKeeper App* dan pedoman penyimpanan pangan BPOM untuk bahan segar yang belum diolah.
2. **Kondisi Zona Penyimpanan (`ml/data/labels.json`):**
   - **`freezer`:** Suhu stabil -18°C.
   - **`chiller`:** Suhu stabil 4°C (rentang kulkas 0–4°C).
   - **`pantry`:** Suhu ruang tropis (28°C).
3. **Skor Kesegaran (`freshness_score`):**
   - Item bahan segar hasil AI dengan `freshness_score < 0.30` diklasifikasikan sebagai **busuk (`0` hari simpan)** dan ditolak untuk disimpan oleh endpoint `POST /api/v1/foods` (`422 VALIDATION_ERROR`).
   - Makanan kemasan atau input manual dikirim tanpa `freshness_score`. Item ini memakai `estimated_days_left` yang diisi pengguna dan tidak memakai tabel di dokumen ini.
4. **Batas Jaminan:** Angka `baseline_mid_days` di bawah merupakan **perkiraan kualitas terbaik (*Quality / Best-by Date*)** untuk bahan segar optimal (`freshness_score = 1.0`), bukan jaminan bebas mikrobiologi. Pengguna tetap diedukasi memeriksa kondisi fisik makanan sebelum dikonsumsi.

---

## 📊 2. Tabel Matriks 10 Komoditas Resmi (`ml/data/labels.json`)

> **Keterangan Format:** Angka utama adalah `baseline_mid_days` (nilai tengah acuan sistem), diikuti rentang `baseline_min_days – baseline_max_days` dalam tanda kurung.

| Kelas Resmi (`detected_food`) | Nama Bahan Makanan | Kategori | `freezer` (-18°C) | `chiller` (4°C) | `pantry` (28°C) | Catatan Penting & Tips Simpan |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| `Apple` | **Apel** | `Fruit` | **240 hari** *(240)* | **35 hari** *(28–42)* | **21 hari** *(21)* | Mengeluarkan gas etilen; pisahkan dari sayuran lain agar tidak cepat layu. |
| `Banana` | **Pisang** | `Fruit` | **75 hari** *(60–90)* | **3 hari** *(3)* | **3,5 hari** *(2–5)* | **Pengecualian zona:** `pantry` lebih lama dari `chiller` karena suhu dingin menyebabkan kulit cepat menghitam (*chilling injury*). |
| `Beef` | **Daging Sapi Segar** | `Meat` | **240 hari** *(120–360)* | **4 hari** *(3–5)* | **0 hari** *(tidak disarankan)* | Simpan di rak paling bawah `chiller` dalam wadah tertutup agar tidak mencemari bahan lain. |
| `Carrot` | **Wortel** | `Vegetable` | **330 hari** *(300–360)* | **17,5 hari** *(14–21)* | **4 hari** *(2–6, tidak disarankan)* | Potong bagian tangkal daun hijau di atasnya agar tidak menyerap kelembapan umbi wortel. |
| `Chicken` | **Daging Ayam Mentah** | `Poultry` | **270 hari** *(270)* | **1,5 hari** *(1–2)* | **0 hari** *(tidak disarankan)* | Sangat rentan bakteri di suhu ruang; bungkus kedap udara sebelum masuk `freezer`. |
| `Cucumber` | **Mentimun** | `Vegetable` | **0 hari** *(tidak disarankan)* | **5 hari** *(4–6)* | **3,5 hari** *(2–5, tidak disarankan)* | Tidak disarankan masuk `freezer` karena kandungan air tinggi merusak tekstur saat dicairkan. |
| `Mango` | **Mangga** | `Fruit` | **210 hari** *(180–240)* | **7 hari** *(7)* | **4 hari** *(3–5)* | Matangkan di `pantry` terlebih dahulu, lalu pindahkan ke `chiller` setelah matang untuk memperlambat pelunakan. |
| `Orange` | **Jeruk** | `Fruit` | **330 hari** *(300–360)* | **15,5 hari** *(10–21)* | **10 hari** *(10)* | Simpan di wadah berventilasi baik agar kulit tetap kering dan tidak berjamur. |
| `Potato` | **Kentang** | `Vegetable` | **330 hari** *(300–360)* | **10,5 hari** *(7–14)* | **45 hari** *(30–60)* | **Pengecualian zona:** `pantry` sejuk, gelap, dan kering jauh lebih tahan lama daripada `chiller` karena suhu dingin mengubah pati kentang menjadi gula. |
| `Tomato` | **Tomat** | `Vegetable` | **60 hari** *(60)* | **6 hari** *(5–7)* | **3 hari** *(1–5)* | Simpan di `pantry` hingga matang merata, lalu pindahkan ke `chiller` untuk memperpanjang masa simpan. |

> **Catatan pembulatan:** Angka pecahan pada tabel (misalnya 3,5 hari atau 17,5 hari) adalah nilai acuan. Kolom `estimated_days_left` dan kolom hari di tabel `shelf_life_rules` (`schema.sql`) bertipe bilangan bulat (`INTEGER`), sehingga nilai pecahan dibulatkan ke bawah (*floor*) menjadi bilangan bulat saat disimpan dan dikembalikan oleh API.

---

## 🧮 3. Formula Kalkulasi Lintas Layanan (ML & Backend Ktor)

### A. Estimasi Umur Simpan (`ml/` — Python FastAPI)
Layanan ML memetakan 20 kelas klasifikasi (`0..9` `Fresh_*` dan `10..19` `Rotten_*` di `ml/data/labels.json`), lalu menghitung `estimated_days_left` untuk ketiga zona (`freezer`, `chiller`, `pantry`) berdasarkan `baseline_mid_days` yang dikalibrasi dengan `freshness_score` hasil inferensi model (dan menghasilkan `0` hari apabila `freshness_score < 0.30`).

### B. Kalkulasi Tanggal Kedaluwarsa & Status Urgensi (`server/` — Kotlin Ktor)
Saat pengguna menyimpan item melalui `POST /api/v1/foods` atau memperbarui zona via `PATCH /api/v1/foods/{id}`, Ktor menghitung tanggal kedaluwarsa dan memetakan status urgensi sesuai aturan resmi Product Owner Sprint 3. Semua perhitungan tanggal memakai zona waktu `Asia/Jakarta`. Cuplikan berikut merangkum logikanya (implementasi di `ShelfLifeService.kt`):

```kotlin
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit

val zone = ZoneId.of("Asia/Jakarta")

// 1. Kalkulasi Tanggal Kedaluwarsa (saat POST / PATCH)
val expiryDate = storageDate.plusDays(estimatedDaysLeft.toLong())

// 2. Kalkulasi Sisa Hari Dinamis (saat GET /api/v1/foods)
val daysLeft = ChronoUnit.DAYS.between(LocalDate.now(zone), expiryDate).toInt()

// 3. Penentuan Status Indikator Visual (Eat Me First Sorting & Notifikasi 07:00)
val status = when {
    daysLeft <= 0 -> "expired"        // Merah (Kedaluwarsa - memicu notifikasi pagi)
    daysLeft <= 2 -> "critical"       // Merah (Kritis 1-2 hari - memicu notifikasi pagi)
    daysLeft <= 5 -> "expiring_soon"  // Kuning (Perhatian 3-5 hari - memicu notifikasi pagi)
    else          -> "fresh"          // Hijau (> 5 hari - aman, tanpa notifikasi pagi)
}
```