# Menghubungkan Aplikasi Android ke Backend

Panduan ini untuk siapa saja yang ingin menjalankan aplikasi Storeat (folder `client/`) dan menyambungkannya ke backend Ktor di komputernya sendiri. Alamat IP setiap orang berbeda, jadi alamat backend **tidak ditulis di kode**. Setiap orang mengisinya di file `client/local.properties` miliknya sendiri.

Rujukan: API Contract (alamat dasar, endpoint, timeout, dan format error).

## Daftar isi

1. [Gambaran singkat](#1-gambaran-singkat)
2. [Pilih skenario](#2-pilih-skenario)
3. [Langkah singkat](#3-langkah-singkat)
4. [Mencari IP laptop](#4-mencari-ip-laptop)
5. [Memasang alamat di aplikasi](#5-memasang-alamat-di-aplikasi)
6. [Memeriksa backend sebelum menjalankan aplikasi](#6-memeriksa-backend-sebelum-menjalankan-aplikasi)
7. [Firewall Windows](#7-firewall-windows)
8. [Mode tiruan (mock)](#8-mode-tiruan-mock)
9. [Endpoint yang dipanggil aplikasi](#9-endpoint-yang-dipanggil-aplikasi)
10. [Pemecahan masalah](#10-pemecahan-masalah)
11. [Catatan untuk tim](#11-catatan-untuk-tim)

---

## 1. Gambaran singkat

```
Aplikasi Android  --HTTP-->  Ktor (port 8080)  --HTTP-->  FastAPI (port 8000)
                                    |
                                    +--> PostgreSQL
```

- Aplikasi Android hanya berbicara dengan **Ktor**. Aplikasi tidak pernah menyambung ke FastAPI atau PostgreSQL secara langsung.
- Karena itu, yang perlu kamu atur hanya **satu alamat**: alamat Ktor.
- Port bawaan menurut kontrak: Ktor `8080`, FastAPI `8000`. Jika backend-mu memakai port lain, sesuaikan semua contoh di bawah.
- Alamat diisi di `client/local.properties` (kunci `storeat.baseUrl`). Saat build, nilainya masuk ke `BuildConfig` dan dibaca aplikasi sebagai `ApiConfig.BASE_URL` (lihat [bagian 5](#5-memasang-alamat-di-aplikasi)).

## 2. Pilih skenario

Alamat yang dipakai bergantung pada tempat aplikasi dijalankan.

| Skenario | Nilai `storeat.baseUrl` | Syarat |
|---|---|---|
| **Emulator Android Studio** | `http://10.0.2.2:8080` (ini default, tidak perlu diisi) | Backend jalan di komputer yang sama dengan emulator. `10.0.2.2` adalah alamat khusus emulator untuk komputer host. |
| **HP asli lewat Wi-Fi** | `http://<IP_LAPTOP>:8080` | HP dan laptop di jaringan Wi-Fi yang sama. Lihat [bagian 4](#4-mencari-ip-laptop). |
| **HP asli lewat kabel USB** | `http://localhost:8080` | USB debugging aktif, lalu jalankan `adb reverse tcp:8080 tcp:8080` (lihat di bawah). |

Jangan pakai `localhost` di emulator. `localhost` di dalam emulator menunjuk ke emulator itu sendiri, bukan ke komputermu.

**Opsi USB (`adb reverse`)** tidak bergantung pada IP, jadi tidak perlu mencari alamat laptop:

```bash
adb reverse tcp:8080 tcp:8080
```

`adb` ada di folder `platform-tools` milik Android SDK. Di Windows biasanya `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`. Perintah ini perlu diulang setiap kali kabel USB dicabut atau `adb` dimulai ulang. Opsi ini belum diuji di proyek ini terhadap aturan jaringan lokal Android 17 (lihat [bagian 10](#10-pemecahan-masalah)).

## 3. Langkah singkat

1. Jalankan backend Ktor dan pastikan ia mendengarkan di semua antarmuka (`0.0.0.0`), bukan hanya `localhost`.
2. Cari alamat yang sesuai dengan skenario ([bagian 2](#2-pilih-skenario) dan [4](#4-mencari-ip-laptop)).
3. Buka `http://<alamat>:8080/health` di browser perangkat yang akan menjalankan aplikasi. Harus muncul JSON `status: ok`.
4. Isi `client/local.properties` ([bagian 5](#5-memasang-alamat-di-aplikasi)), lalu **Sync Project with Gradle Files**.
5. Jalankan aplikasi dari Android Studio.

Jika kamu memakai emulator dengan backend di komputer yang sama, langkah 4 boleh dilewati karena nilai default sudah sesuai.

## 4. Mencari IP laptop

Pakai IP dari adaptor yang tersambung ke Wi-Fi yang sama dengan HP.

**Windows**
```
ipconfig
```
Cari bagian **Wireless LAN adapter Wi-Fi**, lalu baca baris **IPv4 Address**, misalnya `192.168.1.23`.

**macOS**
```bash
ipconfig getifaddr en0
```

**Linux**
```bash
hostname -I
```

Beberapa catatan:
- IP berubah kalau laptop pindah jaringan atau tersambung ulang. Cek lagi bila aplikasi tiba-tiba gagal terhubung.
- Abaikan alamat `169.254.x.x` (tidak tersambung) dan alamat adaptor virtual (VirtualBox, WSL, Hyper-V, Docker).
- Wi-Fi kampus atau kost kadang memblokir komunikasi antar perangkat (*client isolation*). Jika HP tidak bisa membuka `http://<IP_LAPTOP>:8080/health` padahal firewall sudah dibuka, coba hotspot dari HP atau laptop.

## 5. Memasang alamat di aplikasi

Alamat backend dan mode tiruan diatur lewat file **`client/local.properties`**. File ini milik masing-masing komputer dan sudah ada di `.gitignore`, jadi IP pribadimu tidak ikut tercatat di Git.

### Letak file

File ada di folder `client/`, sejajar dengan `settings.gradle.kts` dan `gradlew`.

- Di Android Studio, ubah dropdown panel **Project** dari *Android* ke **Project**, lalu cari `local.properties` di folder `client`.
- Atau di tampilan *Android*: buka grup **Gradle Scripts** di paling bawah. File ini tampil sebagai `local.properties (SDK Location)`.

Android Studio biasanya sudah membuat file ini otomatis, berisi baris `sdk.dir=...`. **Jangan hapus baris `sdk.dir`.** Cukup tambahkan dua baris baru di bawahnya.

Jika file belum ada: klik kanan folder `client` -> **New** -> **File** -> beri nama `local.properties`.

### Isi

```properties
storeat.baseUrl=http://192.168.1.23:8080
storeat.useMock=false
```

| Kunci | Fungsi | Default jika tidak diisi |
|---|---|---|
| `storeat.baseUrl` | Alamat backend Ktor | `http://10.0.2.2:8080` |
| `storeat.useMock` | `true` = data tiruan tanpa backend, `false` = backend sungguhan | `false` |

Aturan penulisan `storeat.baseUrl`:
- Diawali `http://` dan diakhiri dengan nomor port, tanpa garis miring (`/`) di belakang.
- Benar: `http://192.168.1.23:8080`
- Salah: `192.168.1.23:8080` (tanpa `http://`), `http://192.168.1.23:8080/` (ada `/` di akhir), `http://localhost:8080` di emulator.
- Tidak perlu tanda kutip.

### Menerapkan perubahan

1. Simpan `local.properties`.
2. Klik **File -> Sync Project with Gradle Files**.
3. Jalankan ulang aplikasi (**Run**), jangan hanya *Apply Changes*. Nilai ini masuk ke `BuildConfig` saat build, jadi aplikasi harus dibangun ulang.

### Cara kerjanya (untuk yang penasaran)

`client/app/build.gradle.kts` membaca `local.properties` dan membuat dua konstanta `BuildConfig`: `BASE_URL` dan `USE_MOCK`. `ApiConfig` di `core/network/HttpClientProvider.kt` hanya meneruskan nilai itu. Kamu tidak perlu mengubah kode Kotlin untuk berpindah alamat.

## 6. Memeriksa backend sebelum menjalankan aplikasi

Pastikan backend terjangkau dari perangkat yang akan dipakai. Jika langkah ini gagal, aplikasi pasti gagal juga.

1. Di **browser HP atau emulator**, buka:
   ```
   http://<alamat>:8080/health
   ```
   Hasil yang diharapkan (menurut kontrak):
   ```json
   { "status": "ok", "service": "food-management-backend" }
   ```
2. Buka juga:
   ```
   http://<alamat>:8080/api/v1/foods
   ```
   Hasil yang diharapkan: JSON dengan `data` dan `pagination`.

Dari terminal laptop (Git Bash, macOS, atau Linux):
```bash
curl http://<alamat>:8080/health

curl -X POST http://<alamat>:8080/api/v1/foods \
  -H "Content-Type: application/json" \
  -d '{"name":"Tomato","storage_location":"chiller","storage_date":"2026-11-24","freshness_score":0.85,"estimated_days_left":7}'

curl -X POST http://<alamat>:8080/api/v1/prediction/predict-image \
  -F "image=@tomato.jpg"
```
Di Windows PowerShell atau CMD, gunakan Postman, atau `curl.exe` dengan tanda kutip ganda. Isi yang dikirim aplikasi mengikuti kontrak, jadi contoh di atas bisa dipakai untuk membandingkan.

Jika hasil di browser HP berbeda dengan di laptop, masalahnya ada di jaringan atau firewall, bukan di aplikasi.

## 7. Firewall Windows

Untuk HP asli lewat Wi-Fi, Windows biasanya memblokir koneksi masuk ke port 8080. Buka PowerShell sebagai Administrator:

```powershell
New-NetFirewallRule -DisplayName "Ktor 8080" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow
```

Untuk menghapusnya setelah selesai:
```powershell
Remove-NetFirewallRule -DisplayName "Ktor 8080"
```

Jika Wi-Fi terdeteksi sebagai jaringan **Public**, Windows lebih ketat. Ubah ke **Private** di Settings -> Network & internet -> Wi-Fi -> properti jaringan, jika kamu memang berada di jaringan yang kamu percayai.

Emulator memakai `10.0.2.2` dan umumnya tidak terkena masalah firewall ini.

## 8. Mode tiruan (mock)

Jika backend belum siap, aplikasi tetap bisa dicoba dengan `storeat.useMock=true` di `client/local.properties` (lalu Sync dan Run ulang):

- Prediksi foto selalu mengembalikan "Tomato" setelah jeda 2 detik.
- Simpan dan hapus makanan hanya berlaku di memori aplikasi.
- Daftar awal berisi data contoh. Data itu hilang saat aplikasi ditutup.
- Tidak ada koneksi jaringan ke backend.

Dengan `storeat.useMock=false` (default):
- Daftar makanan diambil dari `GET /api/v1/foods` saat layar utama dibuka (setelah login).
- Prediksi, simpan, dan hapus memanggil backend sungguhan.
- Pengingat kedaluwarsa (WorkManager) juga mengambil data dari backend.

## 9. Endpoint yang dipanggil aplikasi

Semua path memakai awalan `/api/v1`. Detail lengkap ada di API Contract.

| Fungsi di aplikasi | Method dan path | Catatan |
|---|---|---|
| Memuat daftar makanan | `GET /api/v1/foods?limit=100` | Aplikasi membaca field `data`. Pagination belum dipakai. |
| Scan foto | `POST /api/v1/prediction/predict-image` | Multipart, field `image`, JPG atau PNG, maksimal 5 MB. |
| Simpan makanan | `POST /api/v1/foods` | JSON dengan field snake_case. |
| Tandai habis | `DELETE /api/v1/foods/{id}` | Respons sukses: 204. |

Nilai `storage_location` yang dikirim aplikasi: `freezer`, `chiller`, `pantry`. Cocokkan dengan kontrak backend terbaru (`docs/api-contract.md` di repository backend), karena versi PDF API Contract 1.0.0 masih menulis `room`.

Timeout klien: koneksi 5 detik, request 30 detik (sesuai kontrak).

Endpoint `GET /health`, `GET /foods/{id}`, dan `PATCH /foods/{id}` ada di kontrak tetapi belum dipakai aplikasi.

Python FastAPI (port 8000) hanya dipanggil oleh Ktor. Tidak perlu mengatur alamat FastAPI di aplikasi.

## 10. Pemecahan masalah

Untuk melihat penyebab pastinya, buka **Logcat** di Android Studio dan filter dengan tag `FoodApi`. Baris `Request gagal` menampilkan jenis exception-nya.

| Pesan di aplikasi | Kemungkinan penyebab |
|---|---|
| "Tidak dapat terhubung ke server. Cek koneksi dan alamat server." | IP atau port salah, backend tidak berjalan, firewall memblokir, HP dan laptop beda jaringan, backend hanya mendengarkan di `localhost`, memakai `localhost` di emulator, atau aturan jaringan lokal Android 17 (lihat di bawah). |
| "Server terlalu lama merespons. Coba lagi." | Backend terhubung tetapi lambat. Biasanya FastAPI tidak merespons dalam 30 detik. |
| "Layanan sedang tidak tersedia." (503) | Ktor berjalan, tetapi FastAPI atau database mati. |
| "Server AI memberi respons tidak valid." (502) | Respons FastAPI tidak sesuai schema prediksi (harus tepat tiga rekomendasi: freezer, chiller, pantry). |
| "Server AI terlalu lama merespons." (504) | FastAPI melewati batas waktu. |
| "Terjadi kesalahan di server (404)." | Path tidak ada di backend, atau `storeat.baseUrl` menunjuk ke layanan lain. |
| "Server belum menerima makanan kemasan (ditolak validasi)." | Backend menolak makanan kemasan (status 422) karena validasi `freshness_score` dan nama. Menunggu keputusan tim backend. |
| "Terjadi kesalahan. Coba lagi." | Kesalahan lain, sering karena isi respons tidak cocok dengan model data aplikasi. Lihat Logcat. |

Cara membedakan penyebab dari waktu munculnya error:
- Muncul **langsung**: port salah atau backend mati (connection refused).
- Muncul setelah **sekitar 5 detik**: alamat tidak terjangkau (salah IP, firewall, beda jaringan) atau koneksi diblokir sistem.

### Android Studio menampilkan `Unresolved reference: BuildConfig`

`BuildConfig` dibuat otomatis oleh Gradle, bukan file yang ditulis manual. Cek berurutan:
1. Di `client/app/build.gradle.kts` ada `buildConfig = true` di dalam `buildFeatures { ... }`, dan dua baris `buildConfigField(...)` di `defaultConfig`.
2. Jalankan **File -> Sync Project with Gradle Files** dan pastikan tab **Build** tidak menampilkan error.
3. Jalankan **Build -> Make Project**. `BuildConfig` baru dibuat saat build.
4. Jika file sudah ada di `app/build/generated/source/buildConfig/debug/...` tetapi editor masih merah, pakai **File -> Invalidate Caches -> Invalidate and Restart**.

### Perubahan `local.properties` tidak berpengaruh

- Pastikan file ada di `client/local.properties` (bukan di `client/app/`).
- Pastikan sudah **Sync** dan menjalankan ulang aplikasi lewat **Run**.
- Pastikan kunci ditulis persis `storeat.baseUrl` dan `storeat.useMock`, tanpa spasi di sekitar tanda `=`.

### Browser HP bisa membuka alamat, tetapi aplikasi gagal

Penyebab yang perlu dicurigai pada proyek ini:

1. **Aturan jaringan lokal Android 17.** Pada Android 17 (API 37), aplikasi yang `targetSdk`-nya 37 harus memegang izin runtime `ACCESS_LOCAL_NETWORK` untuk mengakses alamat jaringan lokal (misalnya `192.168.x.x` dan `10.x.x.x`). Jika izin tidak ada, koneksi TCP diblokir dan hanya berakhir timeout. Proyek ini memakai `targetSdk = 37` dan manifest belum meminta izin itu. Aturan ini hanya berlaku di perangkat atau emulator yang menjalankan Android 17. Sumber: [Local network permission (developer.android.com)](https://developer.android.com/privacy-and-security/local-network-permission).
   - Untuk memastikan: cek versi Android perangkat, lalu sementara ubah `targetSdk = 36` di `client/app/build.gradle.kts` dan jalankan ulang. Jika tersambung, itulah penyebabnya.
   - Jangan commit perubahan `targetSdk` tanpa kesepakatan tim.
2. **HTTP biasa (tanpa HTTPS).** Manifest sudah memakai `android:usesCleartextTraffic="true"`, jadi ini seharusnya tidak jadi masalah. Pastikan baris itu tidak terhapus.
3. **Aplikasi memakai alamat lama.** Pastikan kamu sudah Sync Gradle dan menjalankan ulang aplikasi setelah mengubah `local.properties`.

## 11. Catatan untuk tim

- `client/local.properties` bersifat pribadi dan **tidak boleh di-commit**. File ini sudah ada di `.gitignore`. Jika Git menampilkannya sebagai file baru, periksa `.gitignore` sebelum commit.
- Jangan menulis IP pribadi di kode Kotlin atau di file yang masuk Git.
- Untuk rilis, tentukan alamat server publik dengan HTTPS (misalnya lewat konfigurasi `BuildConfig` per tipe build) dan hapus `usesCleartextTraffic`. Jaringan lokal bukan pilihan untuk pengguna akhir.
- Koleksi Postman untuk pengujian disimpan di `docs/testing/` sesuai API Contract.
