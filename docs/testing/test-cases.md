# QA Test Cases — Storeat (Food Shelf-Life Predictor)

Dokumen ini berisi daftar rancangan skenario pengujian untuk REST API Backend (Ktor), persistensi PostgreSQL, layanan ML (FastAPI), serta integrasi End-to-End dengan aplikasi Android.

*Terakhir diperbarui: 17 Desember 2026 (penambahan TC60 – TC66 dan penyesuaian aturan kontrak Sprint 3 untuk tiket #75 QA-2).*

## A. Backend API & Database Persistence (TC1 – TC33)

| ID | Kategori / Endpoint | Skenario | Input / Langkah Uji | Expected Result |
| :--: | :-- | :-- | :-- | :-- |
| TC1 | `GET /health` | Health Check | Kirim request `GET /health` | `200 OK`, body sesuai API contract |
| TC2 | `POST /api/v1/prediction/predict-image` | Predict Image (valid image) | Upload file gambar makanan (`.jpg`/`.png`, < 5 MB) | `200 OK`, mengembalikan prediksi nama makanan, `freshness_score`, dan estimasi umur simpan |
| TC3 | `POST /api/v1/foods` | Create Food (valid) | Kirim payload JSON lengkap & valid | `201 Created`, body sesuai API contract dengan `id` UUID |
| TC4 | `GET /api/v1/foods` | Get All Foods | Kirim request `GET /api/v1/foods` | `200 OK`, mengembalikan daftar makanan sesuai contract |
| TC5 | `GET /api/v1/foods/{{food_id}}` | Get Food by Valid ID | UUID valid dari hasil TC3 | `200 OK`, detail makanan sesuai contract |
| TC6 | `GET /api/v1/foods/{{food_id}}` | Get Food by Invalid ID | UUID acak tidak terdaftar (`00000000-0000-0000-0000-000000000000`) | `404 Not Found`, error code `FOOD_NOT_FOUND` |
| TC7 | `GET /api/v1/foods/{{food_id}}` | Get Food by Invalid Format ID | Parameter ID bukan UUID (`"abc"`) | `400 Bad Request`, error code `INVALID_INPUT` |
| TC8 | `PATCH /api/v1/foods/{{food_id}}` | Update Food by Valid ID | UUID valid dari TC3 + payload update valid | `200 OK`, data terbarui sesuai contract |
| TC9 | `PATCH /api/v1/foods/{{food_id}}` | Update Food by Invalid ID | UUID acak (`00000000-0000-0000-0000-000000000000`) | `404 Not Found`, error code `FOOD_NOT_FOUND` |
| TC10 | `PATCH /api/v1/foods/{{food_id}}` | Update Food by Invalid Format ID | Parameter ID `"abc"` | `400 Bad Request`, error code `INVALID_INPUT` |
| TC11 | `DELETE /api/v1/foods/{{food_id}}` | Delete Food by Valid ID | UUID valid dari TC3 | `204 No Content` |
| TC12 | `DELETE /api/v1/foods/{{food_id}}` | Delete Food by Invalid ID | UUID acak (`00000000-0000-0000-0000-000000000000`) | `404 Not Found`, error code `FOOD_NOT_FOUND` |
| TC13 | `DELETE /api/v1/foods/{{food_id}}` | Delete Food by Invalid Format ID | Parameter ID `"abc"` | `400 Bad Request`, error code `INVALID_INPUT` |
| TC14 | `POST /api/v1/foods` | Create tanpa field `name` | Payload JSON tanpa key `name` | `422 Unprocessable Entity`, `VALIDATION_ERROR` (`"Harus ada input nama"`) |
| TC15 | `POST /api/v1/foods` | Create dengan `name` kosong / spasi | `name: ""` atau `name: "   "` | `422 Unprocessable Entity`, `VALIDATION_ERROR` (`"Harus ada input nama"`) |
| TC16 | `POST /api/v1/foods` | Create dengan `storage_location` tidak valid | `"Chiller"` (kapital) atau `"kulkas"` | `422 Unprocessable Entity`, `VALIDATION_ERROR` |
| TC17 | `POST /api/v1/foods` | Create valid untuk seluruh lokasi penyimpanan | `chiller`, `freezer`, `pantry` | `201 Created` untuk masing-masing lokasi |
| TC18 | `POST /api/v1/foods` | Create dengan `freshness_score` di luar rentang | `-0.1` dan `1.1` | `422 Unprocessable Entity`, `VALIDATION_ERROR` |
| TC19 | `POST /api/v1/foods` | Create dengan `freshness_score` nilai batas (aturan Sprint 3) | `0.29` (ditolak) dan `0.30`, `1.0` (diterima) | `0.29` menghasilkan `422 VALIDATION_ERROR`; `0.30` dan `1.0` menghasilkan `201 Created` |
| TC20 | `POST /api/v1/foods` | Create dengan `estimated_days_left` negatif, desimal, teks | `-1`, `2.5`, `"lima"` | `400 Bad Request`, `INVALID_INPUT` |
| TC21 | `POST /api/v1/foods` | Create dengan format `storage_date` salah | `"03-11-2026"` (bukan `YYYY-MM-DD`) | `422 Unprocessable Entity`, `VALIDATION_ERROR` |
| TC22 | `POST /api/v1/foods` | Create dengan body kosong atau bukan JSON | `{}` atau teks biasa | `422 Unprocessable Entity`, `VALIDATION_ERROR` |
| TC23 | `PATCH /api/v1/foods/{{food_id}}` | PATCH mengganti `storage_location` | `{"storage_location": "freezer", "estimated_days_left": 60}` | `200 OK` |
| TC24 | `PATCH /api/v1/foods/{{food_id}}` | PATCH dengan `storage_location` tidak valid | `{"storage_location": "lemari"}` | `400 Bad Request`, `INVALID_INPUT` |
| TC25 | `PATCH /api/v1/foods/{{food_id}}` | PATCH dengan body kosong | `{}` | `400 Bad Request`, `INVALID_INPUT` |
| TC26 | `GET /api/v1/foods` | Get All Foods saat database kosong | Kosongkan tabel `foods`, lalu `GET /api/v1/foods` | `200 OK`, mengembalikan array kosong `[]` |
| TC27 | `GET /api/v1/foods/{{food_id}}` | Get by ID setelah record dihapus | UUID yang sudah di-delete | `404 Not Found`, `FOOD_NOT_FOUND` |
| TC28 | `DELETE /api/v1/foods/{{food_id}}` | Delete dua kali pada ID yang sama | UUID yang sudah di-delete | `404 Not Found`, `FOOD_NOT_FOUND` |
| TC29 | Persistensi Data | Kalkulasi `expiry_date` otomatis | `storage_date: "2026-11-04"` + `estimated_days_left: 7` | `expiry_date` otomatis terhitung `"2026-11-11"` |
| TC30 | Persistensi Data | Verifikasi data tersimpan di PostgreSQL | Jalankan query `SELECT` pada tabel `foods` | Seluruh record hasil `POST` muncul akurat di tabel `foods` |
| TC31 | Persistensi Data | Ketahanan data setelah restart container Docker | Jalankan `docker compose restart` (tanpa `-v`) lalu `SELECT` | Seluruh record di tabel `foods` tetap tersimpan utuh |
| TC32 | `POST /api/v1/foods` | Create dengan `name` > 100 karakter | String nama sepanjang 109 karakter | `422 Unprocessable Entity`, `VALIDATION_ERROR` (tidak `500`) |
| TC33 | `POST /api/v1/foods` | Create tanpa field `freshness_score` (opsional) | Payload valid tanpa key `freshness_score` | `201 Created` dengan `freshness_score: null` |

---

## B. End-to-End Android, ML Service & Negative Testing (TC34 – TC43)

| ID | Kategori / Fitur | Skenario | Input / Langkah Uji | Expected Result |
| :--: | :-- | :-- | :-- | :-- |
| TC34 | E2E Android → PostgreSQL | Tambah makanan dari Android Emulator hingga tersimpan ke DB | Buka aplikasi di emulator → input komoditas resmi (`apple`/`tomato`) di `pantry`/`chiller`/`freezer` → simpan → cek daftar UI & query `SELECT * FROM foods;` | Aplikasi tidak crash, item tampil di layar inventaris Android, dan metadata masuk ke tabel `foods` PostgreSQL |
| TC35 | E2E Android → PostgreSQL | Edit dan hapus makanan dari Android Emulator | Pilih item di aplikasi Android → ubah lokasi penyimpanan → simpan → lalu hapus item | Perubahan dan penghapusan tersinkronisasi ke PostgreSQL tanpa crash |
| TC36 | Negative Testing (Media) | Upload file gambar berukuran > 5 MB | Pilih/kirim foto beresolusi tinggi dengan ukuran > 5 MB | `413 IMAGE_TOO_LARGE` dengan pesan `"Ukuran gambar maksimal 5mb"`, tidak crash |
| TC37 | Negative Testing (Media) | Upload file non-gambar | Pilih/kirim file `.pdf`, `.txt`, atau `.mp4` | `415 INVALID_IMAGE_TYPE` dengan pesan `"Format gambar harus JPG, JPEG, atau PNG"` |
| TC38 | Negative Testing (Network) | Akses aplikasi saat backend server mati | Matikan container backend (`docker compose stop backend`), lalu lakukan simpan/muat data komoditas (`apple`) di Android | Aplikasi menampilkan pesan error koneksi yang jelas (tidak force close / freeze) |
| TC39 | ML Prediction Edge Case | Upload foto makanan busuk (*rotten food*) | Upload foto bahan makanan yang sudah busuk/berjamur (`ROTTEN APPLE.jpg`) | Endpoint mengembalikan `200 OK` dengan `freshness_score` rendah (`< 0.30`) / status kedaluwarsa sesuai aturan tanpa error |
| TC40 | Negative Testing (Media) | Request tanpa attachment file gambar | Request `multipart/form-data` tanpa field/file `image` (body kosong atau key salah) | `400 INVALID_INPUT` dengan pesan `"Format body request tidak valid"` |
| TC41 | ML Prediction Consistency | Konsistensi aturan umur simpan berdasarkan `storage_location` | Foto bahan makanan segar yang sama dikirim 3 kali dengan `storage_location` berbeda (`chiller`, `freezer`, `pantry`) | `200 OK`, array `storage_recommendations` mengembalikan 3 lokasi dengan urutan `estimated_days_left` konsisten (sesuai `labels.json`) |
| TC42 | Negative Testing (Service Dependency) | Service ML mati / tidak terjangkau (`503`) | Matikan container ML (`docker compose stop ml`), lalu kirim foto makanan valid ke `POST /api/v1/prediction/predict-image` | `503 ML_SERVICE_UNAVAILABLE` dengan pesan `"Layanan ML tidak dapat dihubungi"` |
| TC43 | E2E Android (UI Priority List) | Pengurutan prioritas kedaluwarsa (*priority-sorted list*) di UI Android | Tambah 3 komoditas resmi (`apple`, `banana`, `tomato`) dengan sisa hari berbeda (`1`, `4`, `10` hari), lalu buka halaman daftar makanan di Android Emulator | Daftar makanan di UI Android otomatis terurut dari sisa hari paling sedikit (Merah `<= 2` di posisi paling atas) dengan indikator warna Merah/Kuning/Hijau yang sesuai |

---

## C. ML Accuracy & Regression — Tiket #74 QA-1 (TC44 – TC59)

**Metode:** sampel gambar dari `qa_sample/` dikirim lewat Ktor (`POST http://localhost:8080/api/v1/prediction/predict-image`) menggunakan `batch_predict_qa.py`. Sebuah sampel dinyatakan **PASS** bila `detected_food` sesuai, kondisi (`fresh`/`rotten`) sesuai dengan `freshness_score`, dan urutan zona penyimpanan valid.

**Cakupan sampel:** 40 gambar, terdiri dari 36 gambar dasar (komoditas `apple`, `banana`, `beef`, `carrot`, `chicken`, `cucumber`, `mango`, `orange`, `potato`, `tomato`; kondisi `fresh` dan `rotten`). `beef` dan `chicken` masing-masing 5 sampel per kondisi, komoditas lain 1 sampel per kondisi. Ditambah 4 sampel tambahan: 3 foto buram (`Blurry_1..3.jpg`) dan `ROTTEN APPLE.jpg` (foto yang sama dengan TC39).

**Kriteria lulus TC komoditas:** seluruh sampel komoditas tersebut (fresh dan rotten) harus PASS. Jika ada yang gagal, TC berstatus FAILED dan rasio PASS dicatat di test report.

| ID | Kategori / Endpoint | Skenario | Input / Langkah Uji | Expected Result |
| :--: | :-- | :-- | :-- | :-- |
| TC44 | ML Accuracy (`predict-image`) | Akurasi `apple` (fresh & rotten) | `Fresh_Apple_1.jpg`, `Rotten_Apple_1.jpg` | `200 OK`, `detected_food` = `Apple`; `freshness_score` tinggi untuk fresh dan rendah untuk rotten |
| TC45 | ML Accuracy (`predict-image`) | Akurasi `banana` (fresh & rotten) | `Fresh_Banana_1.jpg`, `Rotten_Banana_1.jpg` | `200 OK`, `detected_food` = `Banana`; kondisi sesuai `freshness_score` |
| TC46 | ML Accuracy (`predict-image`) | Akurasi `beef` (fresh & rotten, 5 sampel per kondisi) | `Fresh_Beef_1..5.jpg`, `Rotten_Beef_1..5.jpg` | `200 OK`, `detected_food` = `Beef`; kondisi sesuai `freshness_score` |
| TC47 | ML Accuracy (`predict-image`) | Akurasi `carrot` (fresh & rotten) | `Fresh_Carrot_1.jpg`, `Rotten_Carrot_1.jpg` | `200 OK`, `detected_food` = `Carrot`; kondisi sesuai `freshness_score` |
| TC48 | ML Accuracy (`predict-image`) | Akurasi `chicken` (fresh & rotten, 5 sampel per kondisi) | `Fresh_Chicken_1..5.jpg`, `Rotten_Chicken_1..5.jpg` | `200 OK`, `detected_food` = `Chicken`; kondisi sesuai `freshness_score` |
| TC49 | ML Accuracy (`predict-image`) | Akurasi `cucumber` (fresh & rotten) | `Fresh_Cucumber_1.jpg`, `Rotten_Cucumber_1.jpg` | `200 OK`, `detected_food` = `Cucumber`; kondisi sesuai `freshness_score` |
| TC50 | ML Accuracy (`predict-image`) | Akurasi `mango` (fresh & rotten) | `Fresh_Mango_1.jpg`, `Rotten_Mango_1.jpg` | `200 OK`, `detected_food` = `Mango`; kondisi sesuai `freshness_score` |
| TC51 | ML Accuracy (`predict-image`) | Akurasi `orange` (fresh & rotten) | `Fresh_Orange_1.jpg`, `Rotten_Orange_1.jpg` | `200 OK`, `detected_food` = `Orange`; kondisi sesuai `freshness_score` |
| TC52 | ML Accuracy (`predict-image`) | Akurasi `potato` (fresh & rotten) | `Fresh_Potato_1.jpg`, `Rotten_Potato_1.jpg` | `200 OK`, `detected_food` = `Potato`; kondisi sesuai `freshness_score` |
| TC53 | ML Accuracy (`predict-image`) | Akurasi `tomato` (fresh & rotten) | `Fresh_Tomato_1.jpg`, `Rotten_Tomato_1.jpg` | `200 OK`, `detected_food` = `Tomato`; kondisi sesuai `freshness_score` |
| TC54 | ML Accuracy (Chicken vs Potato) | Pembedaan `chicken` dan `potato` serta kewajaran umur simpan | Seluruh sampel Chicken (10) dan Potato (2) | Chicken tidak terdeteksi sebagai Potato (maupun komoditas lain), dan umur simpan `chiller` Chicken mengikuti `shelf-life-rules` (sekitar 1,5 hari), jauh lebih pendek dari Potato (sekitar 10,5 hari) |
| TC55 | ML Performance | Latensi prediksi (via Ktor) | Batch 40 sampel, plus 1 foto yang sama dikirim 20 kali (*repeat*) | Median latensi pada *repeat* ≤ 100 ms; tidak ada request gagal (semua `200 OK`) |
| TC56 | ML Regression (BUG-06) | Regresi foto apel busuk | `ROTTEN APPLE.jpg` (foto yang sama dengan TC39) | `200 OK`, `detected_food` = `Apple`, `freshness_score < 0.30` (bukan `Banana`) |
| TC57 | ML Regression (BUG-06) | Tidak ada respons berpola default `confidence 0.1` / `freshness_score 0.5` | Seluruh batch 40 sampel | Tidak ada sampel dengan pola `0.1 / 0.5` yang mengindikasikan model tidak termuat / fallback default |
| TC58 | ML Robustness | Foto makanan buram (*blur*) | `Blurry_1.jpg`, `Blurry_2.jpg`, `Blurry_3.jpg` | `200 OK` tanpa error; confidence prediksi pada foto buram `< 0.60` sehingga FE menampilkan fallback dan tidak menghasilkan umur simpan yang menyesatkan |
| TC59 | ML Regression (setelah retrain) | Perbandingan hasil setelah *retrain* terhadap `baseline_lengkap` | Jalankan ulang 40 sampel yang sama dengan model hasil retrain | Jumlah PASS ≥ baseline (19/40) dan tidak ada sampel yang sebelumnya PASS menjadi FAIL |

---

## D. Backend Rules & End-to-End Integration — Tiket #75 QA-2 (TC60 – TC66)

| ID | Kategori / Endpoint | Skenario | Input / Langkah Uji | Expected Result |
| :--: | :-- | :-- | :-- | :-- |
| TC60 | Threshold Status (`GET /api/v1/foods`) | Klasifikasi urgensi Merah, Kuning, dan Hijau | Buat item dengan `estimated_days_left`: `0`, `2`, `3`, `5`, dan `6`, lalu panggil `GET /api/v1/foods` | `0–2` hari berstatus Merah (kritis/expired), `3–5` hari Kuning (`expiring_soon`), dan `6` hari Hijau (`fresh`) |
| TC61 | Filter & Paginasi (`GET /api/v1/foods`) | Filter kombinasi `status`, `storage_location`, dan paginasi | Kirim `GET /api/v1/foods?status=...&storage_location=chiller&page=1&limit=5` | `200 OK`, hanya mengembalikan item yang sesuai filter dengan batas jumlah per halaman |
| TC62 | Validasi Skor (`POST /api/v1/foods`) | Penolakan skor busuk `< 0.30` dan penerimaan batas `0.30` | Kirim `freshness_score: 0.29`, lalu ulangi dengan `freshness_score: 0.30` | `0.29` ditolak `422 VALIDATION_ERROR`; `0.30` diterima `201 Created` |
| TC63 | Validasi Komoditas (`POST /api/v1/foods`) | Penolakan nama di luar 10 komoditas resmi | Kirim `name: "Susu UHT"` pada payload `POST /api/v1/foods` | `422 Unprocessable Entity`, `VALIDATION_ERROR` |
| TC64 | Update Zona (`PATCH /api/v1/foods/{{food_id}}`) | Ganti zona wajib menyertakan `estimated_days_left` dan kalkulasi ulang | Kirim `PATCH` tanpa `estimated_days_left`, lalu kirim lengkap dengan `storage_location` + `estimated_days_left` | Tanpa `estimated_days_left` ditolak (`400`/`422`); lengkap menghasilkan `200 OK` dengan `expiry_date` & `days_left` terhitung ulang |
| TC65 | Timeout Dependency (`predict-image`) | Timeout Ktor ke layanan ML FastAPI (`504`) | Jalankan `docker compose pause ml`, lalu kirim gambar valid ke `POST /api/v1/prediction/predict-image` | Setelah ~30 detik Ktor merespons `504 Gateway Timeout` sesuai kontrak (tidak hang) |
| TC66 | E2E Android (Re-test BUG-04, BUG-05 & Notifikasi) | Alur penuh scan → simpan → pindah zona → hapus + notifikasi pagi | *(Menunggu #70–#72)* Scan komoditas segar di emulator, simpan, restart app, ubah zona, hapus (Undo vs selesai), serta picu worker notifikasi | Data tersinkron ke PostgreSQL, bertahan setelah restart, error/fallback tampil ramah tanpa crash, dan notifikasi pagi hanya muncul jika ada item Merah/Kuning |