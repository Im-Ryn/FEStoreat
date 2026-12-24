# QA Bug Report — Storeat

Dokumen ini mencatat temuan bug, ketidaksesuaian kontrak API, dan kendala integrasi yang ditemukan selama proses pengujian QA beserta status perbaikannya.

*Terakhir diperbarui: 21 Desember 2026 (re-test model ML #74 QA-1, bukti: `results/run_20261221_142610`).*

## Ringkasan Status Bug

- **Total Bug Tercatat:** 11
- **Fixed:** 4 (`BUG-01`, `BUG-02`, `BUG-03`, `BUG-09`)
- **Open:** 7 (`BUG-04` s.d. `BUG-08`, `BUG-10`, `BUG-11`)

| ID | Judul Singkat | Komponen | Severity | Status | Terkait TC |
| :--: | :--- | :--- | :---: | :---: | :---: |
| BUG-01 | `GET /api/v1/foods` gagal deserialisasi timestamp | Backend (Ktor) | High | **Fixed** | TC4 |
| BUG-02 | Pipeline CI gagal menjalankan Gradle wrapper | CI/CD | Medium | **Fixed** | - |
| BUG-03 | `SchemaTest` CI gagal karena DDL manual tanpa `DEFAULT now()` | CI/CD & DB | High | **Fixed** | - |
| BUG-04 | Client Android belum terhubung ke REST API Backend (masih mock) | Android (`client/`) | High | **Open** | TC34, TC38, TC66 |
| BUG-05 | Edit lokasi dan hapus item di Android belum tersinkron ke PostgreSQL | Android (`client/`) | High | **Open** | TC35, TC66 |
| BUG-06 | Apel busuk salah terdeteksi sebagai `Potato` | ML (`ml/`) | High | **Open** | TC39, TC56 |
| BUG-07 | `Chicken` busuk tidak terdeteksi busuk (jenis sudah benar) | ML (`ml/`) | Critical | **Open** | TC48, TC54 |
| BUG-08 | `Beef` busuk masih ada yang dinilai belum busuk (jenis sudah benar) | ML (`ml/`) | Critical | **Open** | TC46 |
| BUG-09 | `Fresh_Mango_1.jpg` salah terdeteksi sebagai `Banana` | ML (`ml/`) | Low | **Fixed** | TC50 |
| BUG-10 | Foto buram lolos ambang fallback (`confidence >= 0.60`) | ML (`ml/`) | Medium | **Open** | TC58 |
| BUG-11 | `Orange` busuk dinilai belum busuk | ML (`ml/`) | High | **Open** | - |

---

## Detail Temuan Bug

### BUG-01 — `GET /api/v1/foods` gagal saat membaca kolom timestamp
- **Status:** Fixed
- **Severity:** High
- **Deskripsi:** Endpoint `GET /api/v1/foods` sempat mengembalikan error server akibat ketidaksesuaian tipe data timestamp PostgreSQL pada layer repository.
- **Resolusi:** Diperbaiki pada layer mapping database Ktor sehingga endpoint mengembalikan `200 OK`.

### BUG-02 — Gradle wrapper gagal dieksekusi di GitHub Actions
- **Status:** Fixed
- **Severity:** Medium
- **Deskripsi:** File `gradlew` memiliki line ending CRLF dan belum memiliki izin eksekusi (`+x`) pada runner Linux di `.github/workflows/backend-ci.yml`.
- **Resolusi:** Ditambahkan langkah `sed -i 's/\r$//' gradlew && chmod +x gradlew` pada workflow CI.

### BUG-03 — False-positive pada `SchemaTest` akibat DDL manual di CI
- **Status:** Fixed (PR #87)
- **Severity:** High
- **Deskripsi:** Workflow `.github/workflows/backend-ci.yml` sebelumnya membuat tabel `foods` secara manual tanpa `DEFAULT now()` pada kolom `created_at` dan `updated_at`, sehingga `CREATE TABLE IF NOT EXISTS` pada `schema.sql` dilewati.
- **Resolusi:** DDL manual dihapus dari workflow CI; job `test` kini membuat database `fridge_db_test` kosong lalu menerapkan `server/src/main/resources/db/schema.sql` secara langsung.

### BUG-04 — Client Android belum terhubung ke endpoint Backend (masih menggunakan data mock)
- **Status:** Open (Menunggu tiket `#70` FE-1 & `#71` FE-2)
- **Severity:** High
- **Terkait TC:** `TC34`, `TC38`, `TC66`
- **Langkah Reproduksi:**
  1. Jalankan aplikasi Android di emulator (`http://10.0.2.2:8080`).
  2. Tambahkan item makanan baru dan simpan, atau matikan container `backend` lalu muat ulang beranda.
- **Expected:** Data tersimpan ke PostgreSQL (`SELECT * FROM foods;`) dan muncul pesan error koneksi saat server mati.
- **Actual:** Data hanya tersimpan di state lokal/mock aplikasi dan tidak masuk ke database; aplikasi juga tidak menampilkan error jaringan saat backend dimatikan.

### BUG-05 — Aksi ubah lokasi penyimpanan dan hapus item di Android tidak tersinkron ke PostgreSQL
- **Status:** Open (Menunggu tiket `#70` FE-1)
- **Severity:** High
- **Terkait TC:** `TC35`, `TC66`
- **Langkah Reproduksi:**
  1. Ubah zona penyimpanan item pada UI Android atau klik tombol **"Sudah Habis"** hingga Snackbar selesai.
  2. Periksa tabel `foods` di PostgreSQL.
- **Expected:** Request `PATCH` / `DELETE` dikirim ke backend sehingga record di database ikut berubah atau terhapus.
- **Actual:** Perubahan hanya terjadi di tampilan UI lokal dan tidak memengaruhi data pada PostgreSQL.

### BUG-06 — Apel busuk salah terdeteksi sebagai `Potato`
- **Status:** Open
- **Severity:** High
- **Terkait TC:** `TC39`, `TC56`
- **Langkah Reproduksi:**
  1. Kirim file `qa_sample/ROTTEN APPLE.jpg` ke endpoint predict-image.
- **Expected:** `detected_food` = `"Apple"` dan `freshness_score < 0.30`.
- **Actual (15 Des, `run_20261215_085816`):** `"Potato"` (`confidence: 0.27`), `freshness_score: 0.81`, estimasi `chiller` 7 hari.
- **Re-test 21 Des:** `freshness_score` sudah sesuai, jenis masih salah. `ROTTEN APPLE.jpg` → `Potato` (`0.7682`, freshness `0.2968`); `Rotten_Apple_1.jpg` → `Potato` (`0.8205`, freshness `0.195`).

### BUG-07 — `Chicken` busuk tidak terdeteksi busuk
- **Status:** Open
- **Severity:** Critical
- **Terkait TC:** `TC48`, `TC54`
- **Langkah Reproduksi:**
  1. Jalankan batch prediksi pada 10 sampel `Fresh_Chicken_1..5.jpg` dan `Rotten_Chicken_1..5.jpg`.
- **Expected:** Seluruh sampel terdeteksi sebagai `"Chicken"`; sampel busuk `freshness_score < 0.30`.
- **Actual (15 Des):** `0 / 10` terdeteksi sebagai `Chicken` (4x `Beef`, 3x `Carrot`, 2x `Potato`, 1x `Mango`).
- **Re-test 21 Des:** Jenis benar `10 / 10`, Fresh `5 / 5` lulus, Rotten hanya `2 / 5`. Gagal: `Rotten_Chicken_2` (freshness `0.6929`, confidence `0.8696`), `Rotten_Chicken_4` (`0.4936`, `0.4721`), `Rotten_Chicken_5` (`0.4611`, `0.9876`).

### BUG-08 — `Beef` busuk masih ada yang dinilai belum busuk
- **Status:** Open
- **Severity:** Critical
- **Terkait TC:** `TC46`
- **Langkah Reproduksi:**
  1. Jalankan batch prediksi pada 10 sampel `Fresh_Beef_1..5.jpg` dan `Rotten_Beef_1..5.jpg`.
- **Expected:** Terdeteksi `"Beef"` dengan `freshness_score < 0.30` untuk sampel busuk.
- **Actual (15 Des):** Hanya `2 / 10` lulus; `Rotten_Beef_3.jpg` diberi `freshness_score: 0.96`.
- **Re-test 21 Des:** `9 / 10` lulus, termasuk `Rotten_Beef_3`. Gagal: `Rotten_Beef_1` (freshness `0.584`, confidence `0.9841`).

### BUG-09 — `Fresh_Mango_1.jpg` salah terdeteksi sebagai `Banana`
- **Status:** Fixed
- **Severity:** Low
- **Terkait TC:** `TC50`
- **Langkah Reproduksi:**
  1. Kirim `qa_sample/Fresh_Mango_1.jpg` ke endpoint predict-image.
- **Expected:** `detected_food` = `"Mango"`.
- **Actual (15 Des):** `"Banana"` (`confidence: 0.31`, `freshness_score: 0.94`).
- **Re-test 21 Des:** Lulus pada sampel yang sama.

### BUG-10 — Foto buram lolos ambang fallback
- **Status:** Open
- **Severity:** Medium
- **Terkait TC:** `TC58`
- **Langkah Reproduksi:**
  1. Kirim `qa_sample/Blurry_1.jpg`, `Blurry_2.jpg`, dan `Blurry_3.jpg` ke endpoint predict-image.
- **Expected:** Seluruh foto buram menghasilkan `confidence < 0.60` agar client Android menampilkan UI fallback koreksi manual.
- **Actual (15 Des):** `Blurry_2.jpg` → `"Tomato"` (`0.65`); dua foto lain di bawah `0.60`.
- **Re-test 21 Des:** Memburuk, `1 / 3` lulus. `Blurry_2.jpg` → `Tomato` (`0.9888`); `Blurry_3.jpg` → `Beef` (`0.7471`).

### BUG-11 — `Orange` busuk dinilai belum busuk
- **Status:** Open
- **Severity:** High
- **Langkah Reproduksi:**
  1. Kirim `qa_sample/Rotten_Orange_1.jpg` ke endpoint predict-image.
- **Expected:** `detected_food` = `"Orange"` dan `freshness_score < 0.30`.
- **Actual (21 Des):** `"Orange"` (`confidence: 0.8758`), `freshness_score: 0.7164`.