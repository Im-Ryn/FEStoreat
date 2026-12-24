# Audit Kode Pasca-Sprint 2 -> Target Perbaikan Sprint 3 (STOREAT)

**Objek Audit:** Kode hasil Sprint 2 + progres awal Sprint 3 di branch `main` (`a758748`, per 15 Des 2026)  
**Target Perbaikan:** Dikerjakan di Sprint 3 (terkait tiket `#63`–`#76`) agar alur utama **Android -> Ktor (`:8080`) -> FastAPI (`:8000`) -> PostgreSQL** berjalan live, stabil, dan sesuai kontrak produk.

---

## 0. Keputusan PO yang Sudah Dikunci (`@samuelsamuel026`)

Ketiga aturan produk berikut **sudah final** dan menjadi acuan seragam bagi `@Im-Ryn`, `@YassTriass`, `@satyavirya-a`, dan `@Irends`:

1. **Makanan Kemasan / `addPackagedFood` (US-01) — Disetujui Opsi A:**
   - [x] Jika `freshness_score == null` (**makanan kemasan / input manual US-01**): izinkan `name` bebas (`1–100` karakter), tidak perlu dibatasi ke 10 kelas AI.
   - [x] Jika `freshness_score != null` (**bahan segar hasil AI US-02/03**): tetap wajib 10 kelas resmi dan ditolak `422` bila `freshness_score < 0.30`.
2. **Enum `status` API (Merah `<= 2`, Kuning `3-5`, Hijau `> 5`) — Disetujui Opsi A (4 Enum):**
   - [x] `days_left <= 0` -> `"expired"` (UI: **Merah**)
   - [x] `1 <= days_left <= 2` -> `"critical"` (UI: **Merah**)
   - [x] `3 <= days_left <= 5` -> `"expiring_soon"` (UI: **Kuning**)
   - [x] `days_left > 5` -> `"fresh"` (UI: **Hijau**)
3. **Arsitektur Regresi Stage 2 (`#66`) — Disahkan:**
   - [x] Tetap gunakan **XGBoost Regressor** sesuai implementasi aktif di `main` (`ml/src/inference.py`, `ml/Dockerfile`, `ml/requirements-serve.txt`); tidak perlu migrasi ke Linear Regression.

### Tugas PO & UI/UX Lainnya (`@samuelsamuel026`)
- [ ] (`#64`) Selesaikan frame Figma fallback `confidence < 0.60` + error states (`413`, `422`, `502`/`503`/offline, `504`). Cantumkan aturan eksplisit: **spoilage `< 0.30` dievaluasi sebelum `< 0.60`** dan nol istilah usang (`Telur`, `Susu`, `room`).
- [ ] (`#63`) Serahkan tambahan dataset daging (`Fresh_Chicken`, `Rotten_Chicken`, `Fresh_Beef`, `Rotten_Beef`) dari sumber baru + sisihkan 8–12 foto nyata kamera HP khusus untuk pengujian QA (`#74`).
- [ ] Rapikan papan Project #2: tutup sisa tiket Sprint 2 (`#35` agar slot `On Evaluation` kosong, `#60`, `#33`) dengan catatan carry-over, dan selaraskan jadwal Sprint 3 ke `11–24 Des 2026`.

---

## 1. Frontend Android (`@Im-Ryn` — `client/`)

### Wajib Diperbaiki (`#70` — Blocker Integrasi Live `BUG-04` & `BUG-05`)
- [ ] **Matikan mode mock:** `client/app/src/main/java/com/example/food_shelf_life_predictor/core/network/HttpClientProvider.kt` (L12) -> ubah `USE_MOCK = false` dan hapus `mockFoods` setelah tersambung ke server lokal (`http://10.0.2.2:8080`).
- [ ] **Fix enum zona Pantry (mencegah `422`):** `client/.../features/inventory/FoodItem.kt` (L19) -> ubah `ROOM("room", "Pantry")` menjadi `PANTRY("pantry", "Pantry")`.
- [ ] **Fix nama komoditas saat simpan hasil scan (mencegah `422`):** `client/.../features/inventory/scan/ScanViewModel.kt` (L80) -> ubah `name = labelFor(s.foodKey)` menjadi `name = s.foodKey` (kirim nama kanonik Inggris ke API; label Bahasa Indonesia hanya untuk tampilan UI).
- [ ] **Fix daftar 10 komoditas resmi:** `client/.../features/inventory/scan/FoodClasses.kt` (L9–L20) -> ganti 3 kelas placeholder (`Broccoli`, `Cabbage`, `Egg`) menjadi `Beef`, `Cucumber`, `Mango`.
- [ ] **Fix kebocoran state global:** `client/.../features/inventory/InventoryViewModel.kt` (L40) -> pindahkan `private val _pendingFinished` ke **dalam** `class InventoryViewModel`.
- [ ] **Tambah UI ubah lokasi simpan (`PATCH`):** Sediakan antarmuka ubah zona (`Chiller` / `Freezer` / `Pantry`) yang memanggil `PATCH /api/v1/foods/{id}` dengan mengirim `storage_location` **dan** `estimated_days_left` zona baru.
- [ ] **Tambah enum `CRITICAL` di UI (`#70`):** `client/.../features/inventory/FoodItem.kt` & `FoodItemCard.kt` -> tambahkan `CRITICAL("critical")` pada `FoodStatus` dan petakan ke `UrgentRed` (Merah, sama dengan `EXPIRED`).
- [ ] **Pertahankan `addPackagedFood()` (US-01):** Pastikan `InventoryViewModel.kt` (L123–L143) tetap mengirim `freshnessScore = null` dan `storageLocation = location.apiValue` (`"pantry"`, bukan `"room"`).

### Wajib Diperbaiki (`#71` & `#72`)
- [ ] **Fix urutan safety gate & state dialog (`#71`):** `client/.../features/inventory/components/PredictionResultSheet.kt` (L38–L83) -> ubah `highlight = lowConfidence && !tooRotten` agar koreksi manual tidak disorot saat bahan busuk (`< 0.30`), gunakan `remember(state.photoPath)` untuk `showWarning`, dan terapkan desain error/fallback dari `#64`.
- [ ] **Notifikasi pagi `WorkManager` (`#72` — US-06):** Jadwalkan worker harian pukul `07:00` WIB, tangani izin `POST_NOTIFICATIONS` (API 33+), kirim 1 *daily digest* hanya jika ada item Merah (`<= 2 hari`) atau Kuning (`3–5 hari`), dan sambungkan ke `NotificationsScreen.kt` + `NotificationBell.kt`.

### Jangan Dikerjakan Dulu (YAGNI / Bloat)
- Jangan tambah kode atau fitur baru di `AuthScreen.kt`, `Profile*`, atau `Calendar*` sebelum seluruh poin di atas lulus QA.
- *(Pembersihan 1 menit)*: Hapus 3 import duplikat (`SafeGreen`, `UrgentRed`, `WarningYellow`) di `FoodItemCard.kt` (L33–L38).

---

## 2. Backend & Database (`@YassTriass` — `server/`)

### Wajib Diperbaiki (`#68` & `#69`)
- [x] **Hapus duplikasi build dari Git (`#68`):** Selesai di PR #85 (`server/bin/` dan `ServerTest.kt` dihapus, `server/bin/` masuk `.gitignore`).
- [x] **Fix konflik tipe data `schema.sql` (`#68`):** Selesai di PR #85 (angka desimal dibulatkan aman ke integer + ditambah `SchemaTest.kt`).
- [ ] **Update 4 enum status PO (`#69`):** `server/src/main/kotlin/com/storeat/model/Enums.kt`, `ShelfLifeService.kt` (L29), & `FoodService.kt` (L116–L125) -> tambahkan `CRITICAL("critical")`, ubah pemetaan menjadi `<= 0` (`expired`), `1–2` (`critical`), `3–5` (`expiring_soon`), `> 5` (`fresh`), dukung filter `?status=critical`, dan perbarui `./gradlew test`.
- [ ] **Longgarkan validasi makanan kemasan (`#69`):** `server/src/main/kotlin/com/storeat/service/FoodService.kt` (`addFood` L28–L55 & `updateFood` L141–L164) **dan** `server/src/main/resources/db/schema.sql` (`foods_name_allowed_check` L30–L33) -> dukung 2 jalur input pada `/api/v1/foods`: (1) `freshness_score IS NULL` (makanan kemasan / exp date manual) izinkan `name` bebas `1–100` karakter saat `POST` maupun `PATCH` (`CHECK (freshness_score IS NULL OR name IN (...))`); (2) `freshness_score IS NOT NULL` (bahan segar 10 kelas AI) tetap wajib 10 kelas resmi & tolak `422` jika `< 0.30`. Perbarui test terkait di `FoodPostTest.kt` (L148–L157), `FoodPatchTest.kt`, dan `SchemaTest.kt` agar CI tetap hijau.

---

## 3. Machine Learning (`@satyavirya-a` — `ml/`)

### Wajib Diperbaiki (`#65` — `BUG-06`, `BUG-07`, `BUG-08`, `BUG-09` & Klasifikasi Daging)
- [ ] **Hentikan fallback diam-diam ke bobot acak (`#65`):** `ml/src/inference.py` (L127–L139) -> jangan mengembalikan `200 OK` dengan `mobilenet_v3_small(weights=None)` (`confidence: 0.1`, `freshness_score: 0.5`) ketika file `.pt` tidak ditemukan. Tampilkan status `model_loaded: true/false` di `GET /internal/v1/health` dan kembalikan HTTP `503` jika bobot produksi belum terpasang.
- [ ] **Audit `labels.json` & Retrain Daging (`#65`):** Verifikasi pemetaan indeks `0–19` di `ml/data/labels.json` terhadap `train.py` & `inference.py`, lalu latih ulang `MobileNetV3-Small` dengan dataset daging `#63` untuk menutup temuan QA terbaru (PR #88): **`BUG-07`** (`Chicken` 0/10 benar), **`BUG-08`** (`Beef` 2/10 benar & `Rotten_Beef_3` diberi `freshness_score: 0.96`), **`BUG-09`** (`Fresh_Mango_1` -> `Banana`), dan konfirmasi akhir **`BUG-06`** (`ROTTEN APPLE.jpg`).

### Wajib Diperbaiki (`#66` & `#67`)
- [ ] **Akurasi Regresi (`#66`):** Evaluasi & tingkatkan model **XGBoost Regressor** (sudah disahkan PO) hingga mencapai `MAE <= 1.0 hari` pada zona kritis `chiller` dan `pantry` menggunakan test set & konfigurasi noise yang sama (jangan menurunkan `noise_std_dev` secara artifisial).
- [ ] **Optimasi Latensi (`#67`):** `ml/src/inference.py` (L218, L389–L400, L472–L477) -> cache `get_image_transform_pipeline("inference")` sekali saat `__init__` dan gabungkan inferensi 3 zona (`freezer`, `chiller`, `pantry`) menjadi **1 batch prediksi** (tidak membentuk `pd.DataFrame` 3x per request). Jalankan benchmark `>= 100` gambar memakai bobot terlatih asli dengan target `p50 <= 100 ms` (`p95 <= 200 ms`, HTTP `< 500 ms`).
- [ ] **Hapus file kosong:** Hapus `ml/src/utils.py` (0 byte).

---

## 4. System Integrator & QA (`@Irends` — `docs/`)

### Wajib Diperbaiki (`#74`, `#75`, `#76`)
- [ ] **Verifikasi bobot ML asli sebelum QA (`#74`):** Pastikan file `.pt` dan `.joblib` dari `@satyavirya-a` sudah terpasang di `ml/models/` (cek `GET /internal/v1/health`) sebelum re-test 10 komoditas (`Chicken`/`Beef`) dan `BUG-06`.
- [ ] **Re-test E2E & Negative QA (`#75`):** Uji ulang `BUG-04` (persistensi PostgreSQL + error saat backend mati), `BUG-05` (`DELETE` & `PATCH` lokasi), urutan gate (`< 0.30` sebelum `< 0.60`), validasi file (`413`, `415`), ML mati (`503`), serta notifikasi pagi `WorkManager` (US-06).
- [ ] **Bersihkan dokumen kontrak (`#76`):**
  - `docs/shelf-life-rules.md` -> hapus komoditas lama (`egg`, `milk`, `spinach`, `tofu`) dan referensi `prediction_service.py`; samakan 100% dengan 10 kelas di `ml/data/labels.json`.
  - `docs/api-contract.md` -> hapus contoh `Cherry Tomato`, perbarui Section 5.3 ke 4 enum PO (`expired <= 0`, `critical 1-2`, `expiring_soon 3-5`, `fresh > 5`), dan catat aturan makanan kemasan (`freshness_score = null` izinkan nama bebas).
  - Perbarui `docs/testing/test-cases.md`, `test-report.md`, `bug-report.md` (ganti contoh `Susu UHT`), dan `postman-collection.json`.
  - Hapus file dokumentasi kosong 0-byte yang tidak dipakai (`docs/architecture.md`, `docs/development-guide.md`) jika memang tidak akan diisi.
