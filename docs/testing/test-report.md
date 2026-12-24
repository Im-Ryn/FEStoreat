# QA API, Persistence & E2E Test Report — Storeat

- **Environment:** Local / Docker Compose (`http://localhost:8080`, `db-1`, `backend-1`, `ml-1`)
- **Database:** PostgreSQL 16 (`storeatdb`)
- **Client Emulator:** Android Studio Emulator (`Medium Phone API 37.0`)
- **Terakhir diperbarui:** 17 Desember 2026 (penambahan hasil verifikasi backend Sprint 3 TC60 – TC66 untuk tiket #75 QA-2)

---

## Ringkasan Eksekusi

| Bagian | Cakupan | Total TC | PASS | FAILED | NOT TESTED |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **A** | Backend API & Database Persistence (`TC1 – TC33`) | 33 | 33 | 0 | 0 |
| **B** | E2E Android, ML Service & Negative Testing (`TC34 – TC43`) | 10 | 6 | 4 | 0 |
| **C** | ML Accuracy & Regression — Tiket #74 (`TC44 – TC59`) | 16 | 9 | 6 | 1 |
| **D** | Backend Rules & E2E Integration — Tiket #75 (`TC60 – TC66`) | 7 | 6 | 0 | 1 |
| **Total** | **Seluruh Rangkaian Uji** | **66** | **54** | **10** | **2** |

**Catatan Ringkas:**
- **Bagian A & D (Backend):** Seluruh 33 TC dasar dan 6 TC aturan baru Sprint 3 (`TC60 – TC65`) berjalan **PASS** (termasuk threshold status `0–2` Merah, `3–5` Kuning `expiring_soon`, `> 5` Hijau `fresh`, validasi `freshness_score >= 0.30`, filter 10 komoditas resmi, kalkulasi ulang `PATCH`, dan timeout `504` saat container `ml` di-pause).
- **Bagian B & D (`TC66`):** `TC34`, `TC35`, `TC38` gagal pada Sprint 2 (`BUG-04`, `BUG-05`) karena client Android masih memakai mock data; `TC66` ditandai `NOT TESTED` menunggu selesainya tiket Android `#70`, `#71`, dan `#72`.
- **Bagian C (`#74`):** Baseline 40 sampel sebelum retrain menghasilkan **19/40 PASS** (`TC59` menunggu model hasil retrain dari tim ML).

---

## A. Hasil Backend API & Database Persistence (TC1 – TC33)

| ID | Skenario | Status | Actual Result / Catatan |
| :--: | :-- | :--: | :-- |
| TC1 | `GET /health` | **PASS** | `200 OK`, status service healthy |
| TC2 | `POST /api/v1/prediction/predict-image` (valid) | **PASS** | `200 OK`, mengembalikan prediksi komoditas, `freshness_score`, dan 3 rekomendasi zona |
| TC3 | `POST /api/v1/foods` (valid) | **PASS** | `201 Created`, menghasilkan `id` UUID dan seluruh field sesuai contract |
| TC4 | `GET /api/v1/foods` | **PASS** | `200 OK`, mengembalikan array data makanan dan metadata paginasi |
| TC5 | `GET /api/v1/foods/{{food_id}}` (valid) | **PASS** | `200 OK`, detail item sesuai ID |
| TC6 | `GET /api/v1/foods/{{food_id}}` (tidak terdaftar) | **PASS** | `404 Not Found` (`FOOD_NOT_FOUND`) |
| TC7 | `GET /api/v1/foods/{{food_id}}` (format bukan UUID) | **PASS** | `400 Bad Request` (`INVALID_INPUT`) |
| TC8 | `PATCH /api/v1/foods/{{food_id}}` (valid) | **PASS** | `200 OK`, data terbarui sesuai payload |
| TC9 | `PATCH /api/v1/foods/{{food_id}}` (tidak terdaftar) | **PASS** | `404 Not Found` (`FOOD_NOT_FOUND`) |
| TC10 | `PATCH /api/v1/foods/{{food_id}}` (format bukan UUID) | **PASS** | `400 Bad Request` (`INVALID_INPUT`) |
| TC11 | `DELETE /api/v1/foods/{{food_id}}` (valid) | **PASS** | `204 No Content`, record terhapus dari database |
| TC12 | `DELETE /api/v1/foods/{{food_id}}` (tidak terdaftar) | **PASS** | `404 Not Found` (`FOOD_NOT_FOUND`) |
| TC13 | `DELETE /api/v1/foods/{{food_id}}` (format bukan UUID) | **PASS** | `400 Bad Request` (`INVALID_INPUT`) |
| TC14 | `POST /api/v1/foods` tanpa `name` | **PASS** | `422 Unprocessable Entity` (`VALIDATION_ERROR`) |
| TC15 | `POST /api/v1/foods` dengan `name` kosong/spasi | **PASS** | `422 Unprocessable Entity` (`VALIDATION_ERROR`) |
| TC16 | `POST /api/v1/foods` `storage_location` tidak valid | **PASS** | `422 Unprocessable Entity` (`VALIDATION_ERROR`) |
| TC17 | `POST /api/v1/foods` valid untuk `chiller`, `freezer`, `pantry` | **PASS** | `201 Created` untuk ketiga lokasi |
| TC18 | `POST /api/v1/foods` `freshness_score` di luar `0..1` | **PASS** | `422 Unprocessable Entity` (`VALIDATION_ERROR`) |
| TC19 | `POST /api/v1/foods` `freshness_score` batas (`0.29` vs `0.30`, `1.0`) | **PASS** | Diuji ulang (16 Des 2026): `0` & `0.29` ditolak `422 VALIDATION_ERROR` (`"Makanan sudah tidak layak simpan (freshness_score di bawah 0.3)"`); `0.30` & `1.0` diterima `201 Created` |
| TC20 | `POST /api/v1/foods` `estimated_days_left` negatif/desimal/teks | **PASS** | `400 Bad Request` (`INVALID_INPUT`) |
| TC21 | `POST /api/v1/foods` format `storage_date` salah | **PASS** | `422 Unprocessable Entity` (`VALIDATION_ERROR`) |
| TC22 | `POST /api/v1/foods` body kosong / bukan JSON | **PASS** | `422 Unprocessable Entity` (`VALIDATION_ERROR`) |
| TC23 | `PATCH` mengganti `storage_location` | **PASS** | `200 OK` saat disertai `estimated_days_left` |
| TC24 | `PATCH` dengan `storage_location` tidak valid | **PASS** | `400 Bad Request` (`INVALID_INPUT`) |
| TC25 | `PATCH` dengan body kosong `{}` | **PASS** | `400 Bad Request` (`INVALID_INPUT`) |
| TC26 | `GET /api/v1/foods` saat tabel kosong | **PASS** | `200 OK`, mengembalikan `data: []` |
| TC27 | `GET /api/v1/foods/{{food_id}}` setelah dihapus | **PASS** | `404 Not Found` (`FOOD_NOT_FOUND`) |
| TC28 | `DELETE` dua kali pada ID yang sama | **PASS** | `404 Not Found` (`FOOD_NOT_FOUND`) |
| TC29 | Kalkulasi `expiry_date` otomatis | **PASS** | Diverifikasi di DB (16 Des 2026): `2026-12-16` + `0, 3, 4, 6` hari menghasilkan `2026-12-16`, `2026-12-19`, `2026-12-20`, `2026-12-22` |
| TC30 | Verifikasi data tersimpan di PostgreSQL | **PASS** | Query `SELECT * FROM foods` di container `db` menampilkan seluruh baris yang berhasil `201 Created` |
| TC31 | Ketahanan data setelah `docker compose restart` | **PASS** | Seluruh record di tabel `foods` tetap utuh setelah restart tanpa `-v` |
| TC32 | `POST /api/v1/foods` dengan `name` > 100 karakter | **PASS** | `422 Unprocessable Entity` (`VALIDATION_ERROR`) |
| TC33 | `POST /api/v1/foods` tanpa `freshness_score` | **PASS** | `201 Created` dengan `freshness_score: null` |

---

## B. Hasil E2E Android, ML Service & Negative Testing (TC34 – TC43)

| ID | Skenario | Status | Actual Result / Catatan |
| :--: | :-- | :--: | :-- |
| TC34 | E2E Android tambah makanan hingga PostgreSQL | **FAILED** | UI Android masih memakai mock/local state, request belum terkirim ke backend (`BUG-04`; akan diuji ulang di `TC66` setelah `#70`) |
| TC35 | E2E Android edit dan hapus makanan | **FAILED** | Perubahan dan penghapusan di emulator belum tersinkron ke PostgreSQL (`BUG-05`; akan diuji ulang di `TC66` setelah `#70`) |
| TC36 | Upload gambar > 5 MB | **PASS** | `413 IMAGE_TOO_LARGE` (`"Ukuran gambar maksimal 5mb"`) |
| TC37 | Upload file non-gambar (`.pdf`/`.txt`) | **PASS** | `415 INVALID_IMAGE_TYPE` (`"Format gambar harus JPG, JPEG, atau PNG"`) |
| TC38 | Akses aplikasi Android saat backend mati | **FAILED** | Aplikasi tetap menampilkan daftar mock tanpa error koneksi karena belum terhubung ke server (`BUG-04`; akan diuji ulang setelah `#71`) |
| TC39 | Upload foto makanan busuk (`ROTTEN APPLE.jpg`) | **FAILED** | Catatan historis Sprint 2: terdeteksi `Banana` dengan skor default `0.1 / 0.5` (`BUG-06`; lihat regresi terbaru di `TC56`) |
| TC40 | Request `predict-image` tanpa file `image` | **PASS** | `400 INVALID_INPUT` (`"Format body request tidak valid"`) |
| TC41 | Konsistensi urutan `storage_recommendations` | **PASS** | `200 OK`, mengembalikan 3 zona (`freezer`, `chiller`, `pantry`). *Catatan:* untuk `potato`, `banana`, dan `cucumber`, `pantry` memang lebih lama dari `chiller` sesuai `shelf_life_rules` |
| TC42 | Service ML mati (`docker compose stop ml`) | **PASS** | `503 ML_SERVICE_UNAVAILABLE` (`"Layanan ML tidak dapat dihubungi"`) |
| TC43 | Pengurutan prioritas kedaluwarsa di UI Android | **PASS** | Item di daftar UI terurut dari sisa hari paling sedikit di posisi teratas |

---

## C. Hasil ML Accuracy & Regression — Tiket #74 QA-1 (TC44 – TC59)

- **Sumber Run Baseline:** `results/run_20261215_085816` (40 sampel, model sebelum retrain: `mobilenetv3_best_collab.pt` + `shelflife_regressor.joblib`)
- **Ringkasan Baseline:** **19 / 40 PASS (47,5%)** — 8 komoditas non-daging mencapai **15 / 16 PASS**, sedangkan **Chicken (0/10)** dan **Beef (2/10)** menjadi sumber kegagalan utama.
- **Latensi (`TC55`):** Median **86–88 ms** (memenuhi target `≤ 100 ms`), p95 **144–269 ms**, 0 request gagal.

| ID | Skenario | Status | Actual Result / Catatan |
| :--: | :-- | :--: | :-- |
| TC44 | Akurasi `apple` (fresh & rotten) | **PASS** | `2 / 2 PASS` (`Fresh_Apple_1` dan `Rotten_Apple_1` terdeteksi `Apple` dengan skor sesuai) |
| TC45 | Akurasi `banana` (fresh & rotten) | **PASS** | `2 / 2 PASS` |
| TC46 | Akurasi `beef` (5 fresh, 5 rotten) | **FAILED** | `2 / 10 PASS` (`BUG-08`); sering tertukar ke komoditas lain, dan `Rotten_Beef_3` terdeteksi `Beef` dengan `freshness_score: 0.96` |
| TC47 | Akurasi `carrot` (fresh & rotten) | **PASS** | `2 / 2 PASS` |
| TC48 | Akurasi `chicken` (5 fresh, 5 rotten) | **FAILED** | `0 / 10 PASS` (`BUG-07`); seluruh sampel ayam salah klasifikasi (4x `Beef`, 3x `Carrot`, 2x `Potato`, 1x `Mango`) |
| TC49 | Akurasi `cucumber` (fresh & rotten) | **PASS** | `2 / 2 PASS` |
| TC50 | Akurasi `mango` (fresh & rotten) | **FAILED** | `1 / 2 PASS` (`BUG-09`); `Fresh_Mango_1` terdeteksi `Banana` (`conf 0.31`) |
| TC51 | Akurasi `orange` (fresh & rotten) | **PASS** | `2 / 2 PASS` |
| TC52 | Akurasi `potato` (fresh & rotten) | **PASS** | `2 / 2 PASS` |
| TC53 | Akurasi `tomato` (fresh & rotten) | **PASS** | `2 / 2 PASS` |
| TC54 | Pembedaan `chicken` vs `potato` & umur simpan | **FAILED** | 2 sampel `chicken` salah terdeteksi sebagai `Potato`, dan salah klasifikasi ayam ke komoditas lain menghasilkan umur simpan `chiller` 7–24 hari (seharusnya ~1,5 hari) |
| TC55 | Latensi prediksi via Ktor | **PASS** | `40/40` `200 OK`; median latensi **86–88 ms** (`≤ 100 ms`) |
| TC56 | Regresi `ROTTEN APPLE.jpg` (`BUG-06`) | **FAILED** | Pola lama `Banana 0.1/0.5` hilang, namun `ROTTEN APPLE.jpg` kini terdeteksi `Potato` (`conf 0.27`) dengan `freshness_score: 0.81` (`BUG-06` tetap Open) |
| TC57 | Tidak ada respons default `0.1 / 0.5` | **PASS** | 0 dari 40 sampel menghasilkan pola default `confidence 0.1 / freshness_score 0.5` |
| TC58 | Foto makanan buram (`Blurry_1..3.jpg`) | **FAILED** | `2 / 3` berada di bawah ambang fallback (`conf < 0.60`), namun `Blurry_2.jpg` terdeteksi `Tomato` dengan `conf 0.65` sehingga lolos dari fallback (`BUG-10`) |
| TC59 | Regresi setelah *retrain* model | **NOT TESTED** | Menunggu model klasifikasi & regresi hasil *retrain* Sprint 3 dari tim ML (`#65`, `#66`, `#67`) |

---

## D. Hasil Backend Rules & E2E Integration — Tiket #75 QA-2 (TC60 – TC66)

| ID | Skenario | Status | Actual Result / Catatan |
| :--: | :-- | :--: | :-- |
| TC60 | Klasifikasi urgensi Merah, Kuning, dan Hijau (`GET /api/v1/foods`) | **PASS** | `200 OK`; pemetaan status sesuai aturan Sprint 3 (`0–2` hari Merah, `3–5` hari Kuning `expiring_soon`, `> 5` hari Hijau `fresh`) |
| TC61 | Filter kombinasi `status`, `storage_location`, dan paginasi (`GET /api/v1/foods`) | **PASS** | `200 OK`; mengembalikan item yang sesuai filter dengan batas jumlah per halaman dan metadata `pagination` akurat |
| TC62 | Penolakan skor busuk `< 0.30` dan penerimaan batas `0.30` (`POST /api/v1/foods`) | **PASS** | `freshness_score: 0.29` (dan `0`) ditolak `422 VALIDATION_ERROR`; `freshness_score: 0.30` dan `0.85` diterima `201 Created` |
| TC63 | Penolakan nama di luar 10 komoditas resmi (`POST /api/v1/foods`) | **PASS** | Payload `name: "Susu UHT"` ditolak `422 Unprocessable Entity` (`VALIDATION_ERROR`) |
| TC64 | Ganti zona wajib menyertakan `estimated_days_left` dan kalkulasi ulang (`PATCH`) | **PASS** | `PATCH` tanpa `estimated_days_left` ditolak; `PATCH` lengkap dengan `storage_location` dan `estimated_days_left` merespons `200 OK` dengan `expiry_date` & `days_left` terhitung ulang |
| TC65 | Timeout Ktor ke layanan ML FastAPI (`504`) | **PASS** | Setelah `docker compose pause ml`, endpoint `predict-image` merespons `504 Gateway Timeout` setelah ~30 detik sesuai kontrak (tidak *hang*) |
| TC66 | Alur penuh E2E Android (scan → simpan → pindah zona → hapus + notifikasi pagi) | **NOT TESTED** | Menunggu penyelesaian integrasi client Android pada tiket `#70` (FE-1), `#71` (FE-2), dan `#72` (FE-3) |