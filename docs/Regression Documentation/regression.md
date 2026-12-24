# **Stage 2: Regresi Estimasi Masa Simpan (Shelf-Life Regression)**

**INPUT:**

* FoodKeeper-Data.csv (778 baris, 46 kolom: durasi Pantry, Refrigerate, Freeze beserta Min, Max, Metric, dan varian *After Opening*)  
* perishable\_goods\_management.csv (100.000 baris, 42 kolom; dipakai sebagai referensi spoilage\_sensitivity dan packaging\_score)  
* labels.json (daftar 10 komoditas MVP)

**OUTPUT (Deliverables):**

1. Notebook 05\_shelflife\_regression.ipynb  
2. Model regresi shelflife\_regressor.joblib dan feature\_schema.json *(nama usulan)*  
3. Skrip pembuat dataset latih (dengan *seed* terkunci) dan file datasetnya  
4. regression\_report.md (metrik, uji kewajaran, dan keterbatasan)

---

## **Ringkasan Langkah**

1. EDA Dataset FoodKeeper & Perishable Goods  
2. Audit & Bersihkan Data FoodKeeper  
3. Audit Dataset Perishable Goods  
4. Rancang Fitur & Tabel *Lookup*  
5. Bangun Dataset Latih (Generator Berbasis Aturan)  
6. Pembagian Data (*Split*)  
7. Baseline & Pelatihan Model (XGBoost)  
8. Evaluasi & Uji Kewajaran  
9. Ekspor Model & Skema Fitur  
10. Dokumentasi

---
Bahan Belajar:

https://www.k2view.com/what-is-synthetic-data-generation/

https://www.tonic.ai/guides/how-to-generate-synthetic-data-a-comprehensive-guide

---

## **Langkah Versi Lengkap**

## **1\. EDA Dataset FoodKeeper & Perishable Goods**

**INPUT**

* `FoodKeeper-Data.csv`  
* `perishable_goods_management.csv`  
* `labels.json`

**OUTPUT**

* Ringkasan karakteristik kedua dataset.  
* Informasi struktur, tipe data, distribusi, dan missing values.

**TASK**

1. Membaca kedua dataset menggunakan Pandas.  
2. Memeriksa jumlah baris dan kolom.  
3. Memeriksa tipe data setiap kolom.  
4. Mengidentifikasi missing values dan duplikasi.  
5. Memeriksa distribusi kategori makanan.  
6. Mengidentifikasi kolom yang berpotensi digunakan untuk estimasi shelf life.  
7. Membandingkan kategori makanan pada dataset dengan 10 kategori MVP dalam `labels.json`.

**REASON**

Memahami karakteristik dataset sebelum menentukan fitur yang akan digunakan. Tidak semua kolom dalam dataset relevan atau memiliki makna yang sesuai dengan kebutuhan model.

---

## **2\. Audit & Bersihkan Data FoodKeeper**

**INPUT**

* `FoodKeeper-Data.csv`  
* Hasil EDA tahap 1\.

**OUTPUT**

* `foodkeeper_cleaned.csv`

**TASK**

1. Menghapus kolom yang tidak relevan.  
2. Menghapus data duplikat.  
3. Menangani missing values.  
4. Memeriksa konsistensi nama kategori makanan.  
5. Menstandarkan satuan durasi penyimpanan menjadi hari.  
6. Memisahkan informasi durasi penyimpanan berdasarkan:  
   * Pantry.  
   * Refrigerate.  
   * Freeze.  
7. Memetakan kategori makanan yang tersedia ke dalam 10 kategori MVP.  
8. Memeriksa apakah setiap kategori memiliki informasi durasi penyimpanan yang cukup.

**REASON**

FoodKeeper digunakan sebagai sumber acuan durasi penyimpanan makanan berdasarkan kondisi penyimpanan. Data perlu dibersihkan dan distandarkan agar bisa digunakan sebagai lookup table.

Catatan: Durasi dari FoodKeeper merupakan panduan penyimpanan, bukan hasil pengamatan aktual waktu makanan menjadi busuk.

---

## **3\. Audit Dataset Perishable Goods**

**INPUT**

* `perishable_goods_management.csv`  
* Hasil EDA tahap 1\.

**OUTPUT**

* `perishable_goods_audit.md`  
* `perishable_goods_cleaned.csv` (jika relevan dan valid).

**TASK**

1. Memeriksa definisi setiap kolom.  
2. Mengidentifikasi kolom yang berkaitan dengan:  
   * Shelf life.  
   * Spoilage sensitivity.  
   * Storage condition.  
   * Food category.  
3. Memeriksa sumber dan makna nilai setiap kolom.  
4. Memeriksa apakah terdapat target aktual seperti `remaining_shelf_life_days` atau `days_until_spoilage`.  
5. Mengidentifikasi potensi data leakage.  
6. Menghapus kategori yang tidak relevan dengan MVP.  
7. Menentukan apakah `spoilage_sensitivity` layak digunakan sebagai fitur.

**REASON**

Dataset Perishable Goods tidak boleh langsung dianggap sebagai data aktual kerusakan makanan. Kita perlu memastikan apakah informasi di dalamnya benar-benar dapat mendukung estimasi remaining shelf life.

Jika `spoilage_sensitivity` tidak memiliki definisi atau dasar yang jelas, fitur tersebut tidak digunakan.

---

## **4\. Rancang Fitur & Tabel Lookup**

**INPUT**

* `foodkeeper_cleaned.csv`  
* Hasil audit Perishable Goods.  
* Output Stage 1\.  
* Asumsi kondisi penyimpanan.

**OUTPUT**

* `shelflife_lookup.csv`  
* `feature_schema.json`

**TASK**

Menentukan fitur yang akan digunakan oleh model.

### **Fitur Inti (*Core Features*) MVP**
Karena input aplikasi di sisi pengguna adalah sebuah citra (`image`) melalui Computer Vision (MobileNetV3), fitur yang dihasilkan kamera hanya mendeteksi **jenis makanan** (`category`) dan **tingkat kesegaran** (`freshness_score`). Fitur lingkungan penyimpanan dan durasi acuan diambil secara otomatis dari sistem dan tabel referensi (*lookup*).

| Fitur | Tipe | Sumber & Keterangan |
| :--- | :--- | :--- |
| `category` | Categorical | Prediksi Stage 1 (10 Komoditas MVP) |
| `freshness_score` | Numerical (0.0 - 1.0) | Prediksi Stage 1 dari model MobileNetV3 |
| `storage_location` | Categorical | Lokasi penyimpanan (`Room`, `Chiller`, `Freezer`) |
| `storage_temp` | Numerical (°C) | Asumsi suhu sistem (Room: 28°C, Chiller: 4°C, Freezer: -18°C) |
| `baseline_duration` | Numerical (Hari) | **Diambil langsung dari tabel lookup FoodKeeper** sebagai jangkar (*anchor*) |
| `spoilage_sensitivity` | Numerical (0.1 - 0.9) | Parameter laju pembusukan komoditas (dari referensi Perishable Goods / metadata) |

> **Catatan Penanganan `is_opened` dan `packaging_score` (Kompatibilitas Kontrak 7 Fitur):**
> - Model Computer Vision tidak dapat memprediksi kemasan atau segel terbuka dari foto bahan mentah.
> - Agar tetap kompatibel dengan kontrak backend 7 fitur tanpa membebani model atau user, untuk fase MVP kedua fitur ini ditetapkan sebagai **nilai konstan default**:
>   - `is_opened = 0` (asumsi produk pangan mentah utuh)
>   - `packaging_score = 7` (asumsi kemasan/wadah standar rumah tangga)
> - Pelatihan model regresi tahap awal difokuskan pada sensitivitas fitur inti di atas.

---

### **Tabel Acuan Durasi Simpan 10 Komoditas MVP (`shelflife_lookup.csv`)**
Nilai `baseline_duration` (dalam satuan **hari**) dipetakan dari entri representatif FoodKeeper (kolom `DOP_` dan standar):

| MVP Commodity | FoodKeeper Ref ID & Name | Room / Pantry (28°C) | Chiller (4°C) | Freezer (-18°C) |
| :--- | :--- | :---: | :---: | :---: |
| **Apple** | ID 248: Apples | 21 hari (3 minggu) | 35 hari (5 minggu) | 240 hari (8 bulan) |
| **Banana** | ID 251: Bananas | 3.5 hari (2–5 hari, sesuai aturan QA) | 3 hari | 75 hari (2.5 bulan) |
| **Beef** | ID 40: Beef (steaks) | 0 hari (tidak disarankan) | 4 hari | 240 hari (8 bulan) |
| **Carrot** | ID 279: Carrots, parsnips | 4 hari | 17.5 hari (2.5 minggu) | 330 hari (11 bulan) |
| **Chicken** | ID 116: Chicken parts | 0 hari (tidak disarankan) | 1.5 hari (1–2 hari) | 270 hari (9 bulan) |
| **Cucumber** | ID 283: Cucumbers | 3.5 hari (2–5 hari) | 5 hari | 0 hari (not recommended) |
| **Mango** | ID 265: Papaya, mango, ... | 4 hari | 7 hari (1 minggu) | 210 hari (7 bulan) |
| **Orange** | ID 256: Citrus fruit | 10 hari | 15.5 hari (~2 minggu) | 330 hari (11 bulan) |
| **Potato** | ID 297: Potatoes | 45 hari (1.5 bulan) | 10.5 hari (1.5 minggu)* | 330 hari (11 bulan) |
| **Tomato** | ID 306: Tomatoes | 3 hari (1–5 hari) | 6 hari (5–7 hari) | 60 hari (2 bulan) |

*\*Catatan: Penyimpanan kentang di chiller tidak disarankan USDA karena merubah pati menjadi gula, namun tetap memiliki nilai acuan toleransi.*

Selanjutnya:
1. Menyimpan mapping kategori makanan ke baseline duration (`shelflife_lookup.csv`).
2. Menentukan mapping lokasi penyimpanan ke suhu (`storage_temp`).
3. Menyimpan skema fitur resmi (`feature_schema.json`).

**REASON**

Lookup table menjadi penghubung antara data referensi statis (FoodKeeper) dengan fitur dinamis model. `baseline_duration` bertindak sebagai jangkar (*anchor*), sedangkan `freshness_score` dan faktor lingkungan bertindak sebagai pengurang (*depreciation multiplier*) untuk mengestimasi `estimated_days_left`.

---

## **5\. Bangun Dataset Latih (Rule-Based Synthetic Data Generator)**

**INPUT**

* `shelflife_lookup.csv`  
* Distribusi `freshness_score` dari validasi Stage 1\.  
* Definisi faktor kesegaran.  
* Definisi faktor suhu.  
* Definisi faktor sensitivitas pembusukan jika tersedia.  
* Parameter noise.

**OUTPUT**

* `synthetic_shelflife_dataset.csv`  
* `generator_config.json`

**TASK**

1. Memeriksa kembali apakah tersedia dataset aktual yang memiliki target remaining shelf life.  
2. Jika tidak tersedia, membangun synthetic dataset menggunakan rule-based generator.  
3. Membuat kombinasi:  
   * Kategori makanan.  
   * Freshness score.  
   * Lokasi penyimpanan.  
   * Suhu penyimpanan.  
   * Baseline duration.  
   * Spoilage sensitivity (jika valid).  
4. Menggunakan distribusi freshness score yang mendekati hasil validasi Stage 1\.  
5. Menentukan faktor pengali untuk setiap kondisi.  
6. Menambahkan noise untuk memberikan variasi pada data sintetis.  
7. Membatasi hasil akhir agar tidak bernilai negatif.  
8. Menggunakan random seed agar dataset dapat direproduksi.

**Rumus dasar generator**

Jika `spoilage_sensitivity` valid:

```py
remaining_days = baseline_duration

remaining_days *= freshness_factor
remaining_days *= temperature_factor
remaining_days *= sensitivity_factor
remaining_days *= (1 + noise)

remaining_days = max(remaining_days, 0)
```

Jika `spoilage_sensitivity` tidak valid, faktor tersebut dihilangkan.

**Noise**

Noise merupakan variasi acak yang ditambahkan ke hasil perhitungan.

Contoh implementasi:

```py
import numpy as np

rng = np.random.default_rng(42)

noise = rng.normal(
    loc=0,
    scale=0.05
)
```

Parameter awal:

* `loc=0`: rata-rata noise sebesar 0\.  
* `scale=0.05`: standar deviasi sebesar 5%.  
* `seed=42`: menjaga agar hasil generator dapat direproduksi.

Nilai 5% merupakan asumsi simulasi, bukan hasil pengukuran variasi shelf life aktual.

Disarankan melakukan eksperimen dengan noise 0%, 5%, dan 10% untuk melihat sensitivitas model.

**REASON**

Synthetic dataset digunakan apabila belum tersedia data aktual yang memiliki target remaining shelf life.

Penting: Model yang dilatih menggunakan target sintetis hanya belajar mendekati aturan generator. Nilai evaluasi yang tinggi pada synthetic test set tidak membuktikan bahwa model akurat memprediksi pembusukan makanan di dunia nyata.

---

## **6\. Pembagian Data (Train, Validation, Test Split)**

**INPUT**

* `synthetic_shelflife_dataset.csv`

**OUTPUT**

* `train.csv`  
* `validation.csv`  
* `test.csv`  
* `splits.json`

**TASK**

1. Memisahkan dataset menjadi:  
   * Training: 70%.  
   * Validation: 15%.  
   * Testing: 15%.  
2. Menghindari kebocoran data antara train, validation, dan test.  
3. Memastikan variasi kategori makanan dan lokasi penyimpanan terwakili.  
4. Mengelompokkan sampel yang berasal dari skenario sintetis serupa agar tidak tersebar secara sembarang ke beberapa subset.  
5. Menyimpan informasi pembagian data.

**REASON**

Training digunakan untuk melatih model, validation untuk pemilihan parameter, dan testing untuk evaluasi akhir.

Pembagian perlu memperhatikan kemungkinan sampel sintetis yang sangat mirip agar evaluasi tidak terlalu optimistis.

---

## **7\. Baseline & Pelatihan Model (XGBoost Regression)**

**INPUT**

* `train.csv`  
* `validation.csv`

**OUTPUT**

* Model XGBoost terlatih.  
* Hasil eksperimen hyperparameter.

**TASK**

1. Memisahkan fitur (X) dan target (y).  
2. Melakukan encoding pada fitur kategorikal.  
3. Membuat baseline sederhana, misalnya median remaining days berdasarkan kategori dan lokasi penyimpanan.  
4. Melatih model XGBoost Regressor.  
5. Melakukan hyperparameter tuning.

Parameter yang dapat diuji:

* `n_estimators`  
* `max_depth`  
* `learning_rate`  
* `subsample`  
* `colsample_bytree`  
6. Membandingkan performa XGBoost dengan baseline.  
7. Memilih konfigurasi terbaik berdasarkan validation set.

**REASON**

Baseline digunakan untuk mengetahui apakah XGBoost memberikan peningkatan dibandingkan pendekatan sederhana.

XGBoost dipilih karena mampu menangani hubungan nonlinier antara fitur tabular dan target numerik.

---

## **8\. Evaluasi & Uji Kewajaran**

**INPUT**

* Model terbaik.  
* `test.csv`

**OUTPUT**

* `evaluation_results.csv`  
* Visualisasi evaluasi.  
* Hasil sanity check.

**TASK**

1. Mengukur performa menggunakan:  
   * MAE.  
   * RMSE.  
   * R².  
2. Membandingkan hasil model dengan baseline.  
3. Mengevaluasi performa berdasarkan kategori makanan.  
4. Mengevaluasi performa berdasarkan lokasi penyimpanan.  
5. Memeriksa apakah prediksi bernilai negatif.  
6. Memeriksa apakah prediksi berada dalam rentang yang masuk akal.  
7. Menguji perubahan prediksi ketika freshness score berubah.  
8. Menguji perubahan prediksi ketika suhu penyimpanan berubah.  
9. Melakukan analisis feature importance.  
10. Melakukan eksperimen sensitivitas terhadap noise.

**REASON**

Evaluasi tidak hanya berfokus pada nilai metrik, tetapi juga memastikan perilaku model sesuai dengan logika sistem.

Contohnya:

* Makanan dengan freshness score lebih tinggi seharusnya cenderung memiliki remaining shelf life lebih panjang.  
* Kenaikan suhu penyimpanan dalam kondisi lain yang sama seharusnya tidak meningkatkan remaining shelf life, sesuai asumsi faktor suhu yang digunakan.

Pengujian tersebut harus mempertimbangkan jenis makanan dan kondisi penyimpanannya.

---

## **9\. Ekspor Model & Skema Fitur**

**INPUT**

* Model XGBoost terbaik.  
* Konfigurasi preprocessing.  
* Feature schema.

**OUTPUT**

* `shelflife_regressor.joblib`  
* `feature_schema.json`  
* `shelflife_lookup.csv`

**TASK**

1. Menyimpan pipeline model final (`LocationRoutedShelfLifeRegressor` + `FoodSafetyGuardrailRegressor`) ke format `.joblib`.  
2. Menyimpan skema fitur resmi (`feature_schema.json`).  
3. Memastikan konstanta preprocessing (`ml/src/tabular_preprocess.py`) dapat diimpor bersih saat deserialisasi.  
4. Menguji proses load ulang `.joblib` dan inferensi pada skenario *edge cases* di kedua rute (`chiller`/`pantry` dan `freezer`).  
5. Memastikan urutan dan tipe fitur konsisten dengan kontrak `ml/src/inference.py`.

Contoh:

```py
import joblib
import pandas as pd

shelf_life_pipeline = joblib.load("ml/models/artifacts/shelflife_regressor.joblib")
predicted_raw_days = shelf_life_pipeline.predict(input_features_dataframe)
```

**REASON**

Model diekspor dalam format `.joblib` agar seluruh komponen pipeline — termasuk rekayasa fitur fisika Q10 (`engineer_shelflife_features`), transformasi target `log1p`/`expm1`, *routing* `LocationRoutedShelfLifeRegressor`, dan rem keamanan pangan `FoodSafetyGuardrailRegressor` — tersimpan sebagai satu artefak utuh yang langsung siap dimuat oleh `ml/src/inference.py` tanpa duplikasi kode preprocessing.

---

## **10\. Dokumentasi**

**INPUT**

* Hasil EDA.  
* Hasil audit dataset.  
* Synthetic data generator.  
* Hasil training.  
* Hasil evaluasi.  
* Model final.

**OUTPUT**

* `regression.md`

**TASK**  
Mendokumentasikan:

1. Sumber dataset dan karakteristiknya.  
2. Hasil audit dan proses pembersihan data.  
3. Definisi fitur yang digunakan.  
4. Alasan pemilihan fitur.  
5. Asumsi faktor freshness dan temperature.  
6. Cara pembuatan synthetic dataset.  
7. Parameter noise yang digunakan.  
8. Pembagian train, validation, dan test.  
9. Konfigurasi model XGBoost.  
10. Hasil evaluasi dan sanity check.  
11. Keterbatasan model.  
12. Cara menggunakan model untuk inference.

**REASON**

Dokumentasi diperlukan agar proses pengembangan dapat dipahami, direproduksi, dan dievaluasi kembali.

Keterbatasan utama yang harus dinyatakan adalah bahwa model yang dilatih dengan synthetic target belum tervalidasi terhadap umur simpan aktual makanan.

---

## **11\. Perbandingan Metrik Before vs After (Baseline Sprint 2 Single Quantile vs Sprint 3 Location-Routed)**

Tabel berikut membandingkan performa model **Before** (baseline Sprint 2 `Single Quantile Log1p α=0.40` dari `regression_optimization_experiment_results.json`, serta `Single Quantile Log1p α=0.40` pada Test Set Sprint 3 yang sama) terhadap **After** (`Location-Routed Quantile Log1p: pantry/chiller α=0.40, freezer α=0.48` dari `regression_benchmark_results.json`):

### Perbandingan MAE Kontinu (*Raw*) per Zona & Keseluruhan (3.600 Sampel Test Set)

| Zona Penyimpanan | Before — Sprint 2 `Single Quantile (α=0.40)` MAE (Hari) | Baseline Sprint 3 `Single Quantile (α=0.40)` MAE (Hari) | After — Sprint 3 `Location-Routed (p/c=0.40, f=0.48)` MAE (Hari) | Delta vs Sprint 2 (Hari) | Delta vs Single Sprint 3 (Hari) |
| --- | ---: | ---: | ---: | ---: | ---: |
| **`pantry`** | 0.341 | 0.257 | **0.256** | **-0.085 (-24.9%)** | -0.001 |
| **`chiller`** | 0.401 | 0.271 | **0.268** | **-0.133 (-33.2%)** | -0.003 |
| **`freezer`** | 5.675 | 5.177 | **4.921** | **-0.754 (-13.3%)** | **-0.256** |
| **Overall** | **2.139 (~2.14)** | **1.902** | **1.815** | **-0.324 (-15.1%)** | **-0.087** |

### Ringkasan Metrik Keseluruhan (*Overall*) Before vs After

| Metrik Evaluasi (Test Set) | Before — Sprint 2 `Single Quantile (α=0.40)` | Baseline Sprint 3 `Single Quantile (α=0.40)` | After — Sprint 3 `Location-Routed` |
| --- | ---: | ---: | ---: |
| **MAE Raw (Hari)** | 2.139 | 1.902 | **1.815** |
| **MAE Round `int(round)` (Hari)** | — | 1.895 | **1.809** |
| **MAE Floor `np.floor` (Hari)** | 2.262 | 2.044 | **1.954** |
| **RMSE (Hari)** | 7.265 *(floor)* | 5.972 | **5.785** |
| **R²** | 0.9832 *(floor)* | 0.9897 | **0.9904** |
| **Overestimation Rate Raw (%)** | 25.86% | 24.69% | **25.94%** |
| **Overestimation Rate Round (%)** | — | 11.39% | **12.39%** |

> **Catatan Perbaikan Pembulatan Inferensi (`#66`):** Pipeline produksi (`ml/src/inference.py`) dan verifikasi notebook kini menggunakan pembulatan terdekat `int(round(...))` pada rentang `0..3650` sesudah *zero-guardrail* (menggantikan `np.floor`), sehingga kasus `Chicken` segar (`freshness_score = 0.85`) di `chiller` (`predicted_raw_days = 0.9991`) terprediksi akurat sebagai **`1 hari`** (bukan `0`), sementara prediksi `< 0.5` maupun item yang terkena *zero-guardrail* tetap menghasilkan **`0 hari`**.

---

## **12\. Hasil Evaluasi Terbaru & Breakdown MAE per Zona (Sprint 3 — #66)**

Model produksi terpilih pada `ml/notebooks/experiments/07_shelflife_regression.ipynb` adalah **`Location-Routed Quantile Log1p (pantry/chiller α=0.40, freezer α=0.48) + FoodSafetyGuardrailRegressor`** (`shelflife_regressor.joblib`) dengan konfigurasi generator `noise_std_dev = 0.08`, `anomaly_rate = 0.08`, dan `MAX_TRIANGULAR_DEVIATION_RATIO = 0.10`.

### Ringkasan Metrik Test Set (3.600 Sampel)

| Zona Penyimpanan | Jumlah Sampel | MAE Raw (Hari) | MAE Floor (Hari) | RMSE (Hari) | R² | Overestimation Floor (%) | Status Target Audit (`<= 1.0 hari`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| **`pantry`** | 1.200 | **0.256** | **0.421** | 0.766 | 0.9897 | 2.92% | ✅ Tercapai |
| **`chiller`** | 1.200 | **0.268** | **0.481** | 0.661 | 0.9872 | 2.00% | ✅ Tercapai |
| **`freezer`** | 1.200 | **4.921** | **4.959** | 9.968 | 0.9868 | 22.50% | Batas bawah irreducibel |
| **Overall** | **3.600** | **1.815** | **1.954** | **5.785** | **0.9904** | **9.14%** | — |

### Catatan Batas Matematis Irreducibel & Aturan Keamanan Pangan

1. **Mengapa Overall MAE tidak mungkin `<= 1.0 hari` secara matematis:** Pada zona `freezer`, durasi acuan berkisar antara `60–360 hari`. Dengan gangguan acak lingkungan `noise_std_dev = 0.08` (±8%), lantai kesalahan irreducibel (*Bayes error floor*) pada zona `freezer` sendiri sudah berada di kisaran `~4.8 hari`, sehingga overall MAE tidak dapat turun di bawah `~1.8 hari` tanpa mengurangi noise secara artifisial. Seluruh eksperimen optimasi (termasuk *capped triangular ±10%* dan *location-routed quantile regression*) tetap dipertahankan sebagai rekam jejak bahwa batas tersebut bersifat matematis, sementara **target kritis audit (`MAE <= 1.0 hari` pada zona `chiller` dan `pantry`) sudah tercapai dengan margin lebar**.
2. **Aturan Lokasi Penyimpanan & Guardrail 0 Hari:** Syarat `not is_recommended` telah dilepas dari guardrail `0 hari` agar komoditas dengan `baseline_mid_days > 0` (seperti `Carrot` dan `Cucumber` di `pantry`) konsisten dengan USDA FoodKeeper, `labels.json`, dan `schema.sql`. Lokasi terlarang (`Beef` pantry, `Chicken` pantry, `Cucumber` freezer) tetap dipaksa `0 hari` melalui aturan `baseline_duration <= 0.0` dan guardrail zona bahaya hewani (`Meat`/`Poultry` pada suhu `>= 10°C`).


