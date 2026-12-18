# Menghubungkan Aplikasi Android ke Backend

Panduan ini untuk siapa saja yang ingin menjalankan aplikasi Storeat (folder `client/`) dan menyambungkannya ke backend Ktor di komputernya sendiri. Alamat IP setiap orang berbeda, jadi ikuti langkah di bawah untuk mencari dan memasang alamat yang sesuai.

Rujukan: API Contract 1.0.0 (alamat dasar, endpoint, timeout, dan format error).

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
- Karena itu, yang perlu kamu atur di aplikasi hanya **satu alamat**: alamat Ktor.
- Port bawaan menurut kontrak: Ktor `8080`, FastAPI `8000`. Jika backend-mu memakai port lain, sesuaikan semua contoh di bawah.
- Alamat itu dipasang di `ApiConfig.BASE_URL` (lihat [bagian 5](#5-memasang-alamat-di-aplikasi)).

## 2. Pilih skenario

Alamat yang dipakai bergantung pada tempat aplikasi dijalankan.

| Skenario | `BASE_URL` | Syarat |
|---|---|---|
| **Emulator Android Studio** | `http://10.0.2.2:8080` | Backend jalan di komputer yang sama dengan emulator. `10.0.2.2` adalah alamat khusus emulator untuk komputer host. |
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
4. Ubah `BASE_URL` dan `USE_MOCK` di kode ([bagian 5](#5-memasang-alamat-di-aplikasi)).
5. Jalankan aplikasi dari Android Studio.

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

Buka file ini di Android Studio:

```
client/app/src/main/java/com/example/food_shelf_life_predictor/core/network/HttpClientProvider.kt
```

Ubah objek `ApiConfig`:

```kotlin
object ApiConfig {
    const val BASE_URL = "http://192.168.1.23:8080"   // ganti dengan alamat milikmu
    const val USE_MOCK = false                         // false = pakai backend sungguhan
}
```

Aturan penulisan `BASE_URL`:
- Diawali `http://` dan diakhiri dengan nomor port, tanpa garis miring (`/`) di belakang.
- Benar: `http://192.168.1.23:8080`
- Salah: `192.168.1.23:8080` (tanpa `http://`), `http://192.168.1.23:8080/` (ada `/` di akhir), `http://localhost:8080` di emulator.

Setelah mengubahnya, jalankan ulang aplikasi (Run), jangan hanya Apply Changes.

Nilai di repository adalah IP milik penulis sebelumnya. Itu tidak akan berfungsi di komputermu sampai kamu menggantinya.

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

Jika Wi-Fi terdeteksi sebagai jaringan **Public**, Windows lebih ketat. Ubah ke **Private** di Settings → Network & internet → Wi-Fi → properti jaringan, jika kamu memang berada di jaringan yang kamu percayai.

Emulator memakai `10.0.2.2` dan umumnya tidak terkena masalah firewall ini.

## 8. Mode tiruan (mock)

Jika backend belum siap, aplikasi tetap bisa dicoba dengan `USE_MOCK = true`:

- Prediksi foto selalu mengembalikan "Tomato" setelah jeda 2 detik.
- Simpan dan hapus makanan hanya berlaku di memori aplikasi.
- Daftar awal berisi data contoh. Data itu hilang saat aplikasi ditutup.
- Tidak ada koneksi jaringan ke backend.

Dengan `USE_MOCK = false`:
- Daftar makanan diambil dari `GET /api/v1/foods` saat layar utama dibuka (setelah login).
- Prediksi, simpan, dan hapus memanggil backend sungguhan.

## 9. Endpoint yang dipanggil aplikasi

Semua path memakai awalan `/api/v1`. Detail lengkap ada di API Contract 1.0.0.

| Fungsi di aplikasi | Method dan path | Catatan |
|---|---|---|
| Memuat daftar makanan | `GET /api/v1/foods?limit=100` | Aplikasi membaca field `data`. Pagination belum dipakai. |
| Scan foto | `POST /api/v1/prediction/predict-image` | Multipart, field `image`, JPG atau PNG, maksimal 5 MB. |
| Simpan makanan | `POST /api/v1/foods` | JSON dengan field snake_case. |
| Tandai habis | `DELETE /api/v1/foods/{id}` | Respons sukses: 204. |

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
| "Server AI memberi respons tidak valid." (502) | Respons FastAPI tidak sesuai schema prediksi (harus tepat tiga rekomendasi: freezer, chiller, room). |
| "Server AI terlalu lama merespons." (504) | FastAPI melewati batas waktu. |
| "Terjadi kesalahan di server (404)." | Path tidak ada di backend, atau `BASE_URL` menunjuk ke layanan lain. |
| "Terjadi kesalahan. Coba lagi." | Kesalahan lain, sering karena isi respons tidak cocok dengan model data aplikasi. Lihat Logcat. |

Cara membedakan penyebab dari waktu munculnya error:
- Muncul **langsung**: port salah atau backend mati (connection refused).
- Muncul setelah **sekitar 5 detik**: alamat tidak terjangkau (salah IP, firewall, beda jaringan) atau koneksi diblokir sistem.

### Browser HP bisa membuka alamat, tetapi aplikasi gagal

Penyebab yang perlu dicurigai pada proyek ini:

1. **Aturan jaringan lokal Android 17.** Pada Android 17 (API 37), aplikasi yang `targetSdk`-nya 37 harus memegang izin runtime `ACCESS_LOCAL_NETWORK` untuk mengakses alamat jaringan lokal (misalnya `192.168.x.x` dan `10.x.x.x`). Jika izin tidak ada, koneksi TCP diblokir dan hanya berakhir timeout. Proyek ini memakai `targetSdk = 37` dan manifest belum meminta izin itu. Aturan ini hanya berlaku di perangkat atau emulator yang menjalankan Android 17. Sumber: [Local network permission (developer.android.com)](https://developer.android.com/privacy-and-security/local-network-permission).
   - Untuk memastikan: cek versi Android perangkat, lalu sementara ubah `targetSdk = 36` di `client/app/build.gradle.kts` dan jalankan ulang. Jika tersambung, itulah penyebabnya.
   - Jangan commit perubahan `targetSdk` tanpa kesepakatan tim.
2. **HTTP biasa (tanpa HTTPS).** Manifest sudah memakai `android:usesCleartextTraffic="true"`, jadi ini seharusnya tidak jadi masalah. Pastikan baris itu tidak terhapus.
3. **Aplikasi memakai alamat lama.** Pastikan kamu menjalankan ulang aplikasi setelah mengubah `BASE_URL`.

## 11. Catatan untuk tim

- `BASE_URL` ditulis langsung di kode, sehingga setiap orang mengubah file yang sama. Jangan ikut commit perubahan IP pribadimu. Sebelum commit, periksa `git diff` pada `HttpClientProvider.kt`, dan kembalikan nilai `BASE_URL` jika tidak sengaja ikut berubah.
- Untuk rilis, ganti ke alamat server publik dengan HTTPS dan hapus `usesCleartextTraffic`. Jaringan lokal bukan pilihan untuk pengguna akhir.
- Koleksi Postman untuk pengujian disimpan di `docs/testing/` sesuai API Contract.
