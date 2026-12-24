# **Computer Vision Model Evaluation & Edge-Case**

**INPUT:** `mobilenetv3_best.pt`

**OUTPUT:** `04_model_evaluation.ipynb evaluate.py` 

Bisa Buat Belajar:

[Evaluation Metrics pada Computer Vision dari Klasifikasi hingga Deteksi Objek \| by Kristian Wilianto \| Data Folks Indonesia \| Medium](https://medium.com/data-folks-indonesia/evaluation-metrics-pada-computer-vision-dari-klasifikasi-hingga-deteksi-objek-5049d3fd90d2) 

## **Ringkasan Langkah:**

1. Muat Model & Test Set, Cek Kebocoran Data  
2. Inferensi Batch & Definisi *Freshness Score*  
3. Hitung Metrik Utama (Macro-F1, *Rotten→Fresh Error Rate*, Interval Confidence)  
4. Confusion Matrix Tiga Tingkat (20×20, Komoditas 10×10, Status 2×2)  
5. Evaluasi Skor: ROC-AUC & Kalibrasi  
6. Evaluasi *Confidence Threshold* (*Coverage* vs Akurasi)  
7. Analisis Error (*Error Analysis*)  
8. Uji SemiFresh sebagai Hipotesis  
9. Uji Generalisasi: Per Sumber, Ketahanan, dan Foto Nyata  
10. Evaluasi Stage 2 & *End-to-End*, Ukuran Model, dan Latensi  
11. Laporan Akhir & Keputusan

## **Langkah Versi Lengkap** 

### **Langkah 1: Muat Model & Test Set, Cek Kebocoran Data**

**TASK:**

1. Memuat `mobilenetv3_best.pt` dan mengatur model ke mode `model.eval()` dengan `torch.no_grad()`.  
2. Memuat **test set** sesuai daftar path di `splits.json` dengan *transform* standar (Resize, CenterCrop, Normalize, **tanpa augmentasi acak**).  
3. Memverifikasi **tidak ada gambar dengan `group_id` atau hash (MD5/pHash) yang sama** antara train dan test. Catat hasilnya.  
4. Memuat `labels.json` dan memastikan indeks 0–19 sesuai dengan yang dipakai saat training.

**REASON:**

* **Menjamin pengujian objektif.** Test set hanya boleh dipakai untuk mengukur generalisasi, bukan untuk memilih *epoch*, *threshold*, atau *hyperparameter*.  
* **Kebocoran data membuat semua angka evaluasi terlalu optimis.** Dataset publik sering berisi hasil augmentasi dari foto yang sama; jika satu versi masuk train dan versi lainnya masuk test, model terlihat akurat padahal hanya menghafal.  
* **Urutan indeks yang salah menghasilkan metrik yang keliru tanpa error apa pun.** Memuat `labels.json` yang sama dengan saat training mencegah kesalahan diam-diam ini.

---

### **Langkah 2: Inferensi Batch & Definisi *Freshness Score***

**TASK:**

1. Menjalankan model pada seluruh test set dan menyimpan: label asli, prediksi, dan **20 probabilitas softmax** untuk setiap gambar.  
2. Mengunci definisi *freshness score* dan mengimplementasikannya sekali di `evaluate.py` (dipakai ulang oleh tahap lain):

| probs \= torch.softmax(logits, dim=1)\[0\]      \# 20 probabilitas\# indeks Fresh\_c dan Rotten\_c diambil dari labels.json (berdasarkan nama kelas, bukan asumsi urutan)p\_fresh  \= probs\[fresh\_idx\]                  \# 10 nilai, satu per komoditasp\_rotten \= probs\[rotten\_idx\]                 \# 10 nilaicommodity       \= (p\_fresh \+ p\_rotten).argmax()   \# komoditas \= jumlah dua kelasnya terbesarconfidence      \= (p\_fresh \+ p\_rotten)\[commodity\] \# keyakinan soal jenis bahanfreshness\_score \= p\_fresh\[commodity\] / (p\_fresh\[commodity\] \+ p\_rotten\[commodity\]) |
| :---- |

3. Menyimpan hasil ke tabel (misalnya DataFrame): path, label asli, komoditas asli, status asli, komoditas prediksi, status prediksi, `confidence`, `freshness_score`, dan `source`.

**REASON:**

* **Model punya 20 output, sehingga `P(Fresh_Apple)` saja tidak bisa dipakai sebagai skor.** Nilainya ikut turun saat model ragu soal jenis buahnya. Menormalkan ulang hanya antara Fresh dan Rotten pada komoditas yang diprediksi membuat skor murni mencerminkan kondisi kesegaran (0–1).  
* **Keraguan soal jenis bahan ditangani terpisah lewat `confidence`**, yang nanti dipakai sebagai *gate* (Langkah 6). Dua pertanyaan berbeda ("bahan apa?" dan "seberapa segar?") tidak boleh tercampur dalam satu angka.  
* **Satu definisi yang dikunci mencegah angka yang tidak bisa dibandingkan** antara evaluasi (Anggota 4), regresi Stage 2, dan inferensi di API.  
* **Menyimpan seluruh probabilitas** membuat langkah 3–9 bisa dihitung tanpa menjalankan ulang model.

---

### **Langkah 3: Hitung Metrik Utama (Macro-F1, *Rotten→Fresh Error Rate*, Interval Kepercayaan)**

**TASK:**

1. Menghitung dengan `sklearn.metrics`: *accuracy*, *precision*, *recall*, dan *F1-score* per kelas, beserta **macro average** dan **weighted average**.  
2. Menghitung **«Rotten→Fresh error rate»**: persentase gambar berstatus Rotten yang diprediksi Fresh (dengan komoditas benar maupun salah), secara keseluruhan dan per komoditas.  
3. Menghitung **akurasi komoditas** (10 kelas) dan **akurasi status** (Fresh vs Rotten) secara terpisah.  
4. Menghitung **interval kepercayaan 95%** untuk metrik utama dengan *bootstrap* pada test set.  
5. Membandingkan hasil dengan target awal (akurasi ≥ 75% pada Definition of Done Training) dan dengan *baseline* sederhana (misalnya menebak kelas mayoritas).

**REASON:**

* **Akurasi saja tidak cukup dan menyesatkan jika kelas tidak seimbang.** Macro-F1 memperlakukan semua kelas setara; kelas kecil tidak tertutup oleh kelas besar.  
* **Kesalahan "busuk dibaca segar" paling berisiko bagi pengguna**, karena aplikasi bisa menyatakan bahan aman padahal tidak. Metrik khusus ini membuat risiko tersebut terlihat, bukan tersembunyi dalam rata-rata.  
* **Memisahkan akurasi komoditas dan status** menunjukkan apakah masalahnya ada pada pengenalan jenis atau penilaian kondisi.  
* **Test set kecil menghasilkan metrik yang sangat berfluktuasi.** Dengan total sekitar 1.600 gambar dan test 15%, hanya sekitar 12 gambar per kelas. Interval kepercayaan mencegah tim menafsirkan selisih 1–2 gambar sebagai perbedaan performa nyata.  
* **Pembanding (*baseline*) memberi konteks** apakah angka yang diperoleh benar-benar berarti.

---

### **Langkah 4: Confusion Matrix Tiga Tingkat (20×20, Komoditas 10×10, Status 2×2)**

**TASK:**

1. Membuat confusion matrix **20×20** (dinormalisasi per baris) dengan `seaborn.heatmap`.  
2. Membuat confusion matrix **komoditas 10×10** (gabungkan Fresh dan Rotten tiap komoditas).  
3. Membuat confusion matrix **status 2×2** (Fresh vs Rotten), baik secara keseluruhan maupun per komoditas.  
4. Membuat tabel rincian jenis error: **salah komoditas**, **komoditas benar tetapi status salah**, dan **salah keduanya**.  
5. Menandai 5 pasangan kelas yang paling sering tertukar.

**REASON:**

* **Matriks 20×20 sulit dibaca**, sehingga pola kesalahan sering terlewat. Dua matriks yang lebih kecil menjawab dua pertanyaan berbeda secara langsung.  
* **Dua jenis error berdampak berbeda pada Stage 2\.** Salah komoditas mengubah seluruh basis masa simpan (misalnya daging vs buah), sedangkan salah status hanya menggeser estimasi dalam komoditas yang sama.  
* **Pasangan yang sering tertukar** (misalnya Tomato vs Orange, atau Rotten vs Fresh pada komoditas tertentu) memberi petunjuk konkret untuk perbaikan data atau augmentasi.

---

### **Langkah 5: Evaluasi Skor: ROC-AUC & Kalibrasi**

**TASK:**

1. Memperlakukan *freshness score* sebagai klasifier biner dan menghitung **ROC-AUC Fresh vs Rotten per komoditas** (label asli: Fresh \= 1, Rotten \= 0). Tampilkan kurva ROC.  
2. Membuat **reliability diagram** (kurva kalibrasi) dan menghitung **ECE** serta **Brier score**.  
3. Memeriksa histogram sebaran skor untuk Fresh dan Rotten: apakah menumpuk di dekat 0 dan 1 (terlalu yakin)?  
4. Jika kalibrasi buruk, menerapkan **temperature scaling** yang dipasang pada **data validation** (bukan test), lalu mengukur ulang metrik di test set.

**REASON:**

* **Skor kesegaran dipakai langsung sebagai input numerik oleh regresi Stage 2\.** Nilainya harus bisa dipercaya: skor 0,8 sebaiknya benar-benar berarti sekitar 80% kemungkinan segar.  
* **Model yang dilatih dengan cross-entropy sering terlalu yakin**, sehingga skor menumpuk di ujung. Hal ini perlu diukur, bukan diasumsikan.  
* **ROC-AUC lebih bermakna untuk skor biner per komoditas** daripada untuk 20 kelas sekaligus, karena langsung menguji kemampuan skor memisahkan segar dan busuk di semua ambang.  
* **Kalibrasi dipasang di validation agar test tetap objektif.** Memasangnya di test sama dengan membocorkan jawaban.

---

### **Langkah 6: Evaluasi *Confidence Threshold* (*Coverage* vs Akurasi)**

**TASK:**

1. Menggunakan `confidence` dari Langkah 2 sebagai *gate*, lalu menghitung untuk berbagai ambang (termasuk **0,60** yang sudah dirancang): persentase prediksi yang lolos (*coverage*) dan akurasi serta *Rotten→Fresh error rate* **pada prediksi yang lolos**.  
2. Membuat kurva *coverage* vs akurasi.  
3. Memilih ambang berdasarkan **data validation**, lalu melaporkan hasilnya di test set. Jangan memilih ambang dari test.  
4. Mencatat jenis gambar yang paling sering ditolak *gate* (misalnya terlalu gelap atau banyak objek).

**REASON:**

* **Alur aplikasi meminta pengguna mengonfirmasi bahan saat keyakinan rendah.** Ambang 0,60 perlu dibuktikan: terlalu rendah meloloskan prediksi buruk, terlalu tinggi membuat pengguna sering diminta mengonfirmasi manual.  
* **Trade-off ini hanya terlihat jika coverage dan akurasi dilaporkan bersamaan.** Akurasi tinggi dengan coverage 30% berarti sistem menolak sebagian besar foto.  
* **Memilih ambang di validation menjaga test tetap bersih.**

---

### **Langkah 7: Analisis Error (*Error Analysis*)**

**TASK:**

1. Menyaring gambar test yang salah prediksi dan menyimpannya ke `errors.csv` (path, label asli, prediksi, `confidence`, `freshness_score`, sumber).  
2. Menampilkan grid gambar salah (misalnya 30 gambar terparah berdasarkan `confidence` tertinggi yang salah, serta sampel acak), dikelompokkan per jenis error dari Langkah 4\.  
3. Mengelompokkan penyebab secara manual: pencahayaan gelap, sudut atau *crop* yang membuang bagian busuk, busuk masih samar, latar mengganggu, objek ganda, atau **label dataset yang meragukan**.  
4. Menghitung proporsi tiap penyebab dan menuliskan rekomendasi (augmentasi, tambah data, perbaiki label).

**REASON:**

* **Angka metrik menunjukkan seberapa sering salah, bukan mengapa.** Melihat gambar langsung memberi wawasan kualitatif yang menentukan perbaikan berikutnya.  
* **Kesalahan dengan keyakinan tinggi adalah yang paling berbahaya dan paling informatif**, karena sering menandakan label salah atau bias data, bukan sekadar model kurang belajar.  
* **Sebagian "error" sebenarnya label dataset yang salah.** Memisahkannya mencegah tim memperbaiki model untuk masalah yang sebenarnya ada di data.  
* **`errors.csv` membuat temuan bisa ditelusuri** dan dibagikan ke anggota yang menangani EDA dan preprocessing.

---

### **Langkah 8: Uji SemiFresh sebagai Hipotesis**

**TASK:**

1. Menjalankan model pada `SemiFresh_Banana`, `SemiFresh_Beef`, dan `SemiFresh_Chicken`, lalu menghitung *freshness score* dengan definisi yang sama.  
2. Membandingkan sebaran skor **Fresh, SemiFresh, dan Rotten pada komoditas yang sama** (boxplot atau histogram berdampingan).  
3. Mengecek **urutan median** (Fresh \> SemiFresh \> Rotten) dan **tingkat tumpang tindih** antar kelompok. Hitung AUC Fresh vs SemiFresh dan SemiFresh vs Rotten.  
4. Melaporkan persentase SemiFresh yang skornya jatuh di zona tengah (misalnya 0,3–0,7) sebagai pengamatan, bukan sebagai target.  
5. Memastikan data SemiFresh **tidak dipakai untuk menyetel** model, ambang, atau kalibrasi.

**REASON:**

* **Model dilatih dengan batas tegas Fresh vs Rotten**, sehingga skor SemiFresh bisa saja tetap mendekati 0 atau 1\. Klaim bahwa skornya akan berada di tengah adalah hipotesis yang harus diuji.  
* **Yang penting untuk aplikasi adalah urutannya.** Jika skor SemiFresh konsisten berada di antara Fresh dan Rotten, skor bisa dipakai sebagai ukuran kesegaran yang berkelanjutan; jika tidak, tim perlu tahu keterbatasannya.  
* **SemiFresh hanya tersedia untuk 3 komoditas**, sehingga kesimpulan tidak boleh digeneralisasi ke 7 komoditas lain.  
* **Memisahkan SemiFresh dari proses penyetelan** menjaga ujian ini jujur.

---

### **Langkah 9: Uji Generalisasi: Per Sumber, Ketahanan, dan Foto Nyata**

**TASK:**

1. **Per sumber:** menghitung metrik utama secara terpisah untuk gambar yang berasal dari Kaggle, Mendeley, dan Roboflow (menggunakan kolom `source`). Untuk komoditas yang punya lebih dari satu sumber, bandingkan performanya antar sumber.  
2. **Uji ketahanan:** menerapkan gangguan buatan pada test set (digelapkan, diburamkan, diputar, di-*crop* tidak simetris) dan mengukur penurunan metrik pada tiap tingkat gangguan.  
3. **Foto nyata:** mengumpulkan sekitar **50–100 foto dari HP** (bahan MVP di kulkas, dapur, atau kamar kost dengan pencahayaan dan latar bervariasi), memberi label manual, lalu mengevaluasinya dengan metrik yang sama. Laporkan terpisah dari test set.  
4. Mencatat selisih performa antara test set publik dan foto nyata.

**REASON:**

* **Dataset publik umumnya foto studio dengan latar bersih**, sedangkan pengguna (anak kost, ibu rumah tangga, karyawan) memotret dalam kondisi redup dan berantakan. Foto nyata adalah ukuran paling jujur performa aplikasi.  
* **Selisih performa antar sumber menunjukkan pergeseran domain.** Jika model bagus di satu sumber tetapi buruk di yang lain, ada risiko ketergantungan pada gaya foto tertentu.  
* **Uji ketahanan mengungkap kelemahan sebelum pengguna menemukannya** dan memberi dasar konkret untuk memilih augmentasi.  
* **Set foto nyata kecil, tetapi nilainya besar.** Walau tidak cukup untuk kesimpulan statistik yang kuat, sudah cukup untuk melihat apakah ada penurunan besar.

---

### **Langkah 10: Evaluasi Stage 2 & *End-to-End*, Ukuran Model, dan Latensi**

**TASK:**

1. **Stage 2 (regresi masa simpan):** melaporkan MAE, RMSE, dan R² pada data uji Stage 2, ditambah **uji kewajaran**:  
   * prediksi berada dalam rentang FoodKeeper untuk komoditas dan lokasi simpan tersebut,  
   * suhu lebih tinggi menghasilkan sisa hari lebih sedikit,  
   * skor kesegaran lebih rendah menghasilkan sisa hari lebih sedikit.  
2. **End-to-end:** menjalankan alur lengkap (foto → komoditas dan skor → estimasi hari) pada foto nyata dari Langkah 9, lalu menilai apakah estimasi masuk akal dan di mana error Stage 1 merambat ke Stage 2\.  
3. **Ukuran model:** mencatat ukuran file `.pt` (dan `.onnx` jika dipakai).  
4. **Latensi:** mengukur waktu inferensi per gambar di CPU (median dan persentil ke-95) pada beberapa ratus gambar setelah *warm-up*.

**REASON:**

* **Data Stage 2 sebagian besar sintetis**, sehingga R² tinggi bukan bukti akurasi di dunia nyata. Uji kewajaran terhadap rentang FoodKeeper dan arah hubungan (suhu, kesegaran) adalah pemeriksaan yang lebih bermakna.  
* **Error Stage 1 merambat ke Stage 2\.** Salah komoditas atau skor yang tidak terkalibrasi menggeser estimasi hari, dan ini hanya terlihat dengan pengujian *end-to-end*.  
* **Ukuran dan latensi adalah syarat nyata untuk dipakai di aplikasi**, bukan sekadar pelengkap. Latensi dilaporkan sebagai median dan p95, bukan satu angka rata-rata.

---

### **Langkah 11: Laporan Akhir & Keputusan**

**TASK:**

1. Menyimpan seluruh angka ke `metrics.json` dan gambar penting (confusion matrix, kurva ROC, reliability diagram, boxplot SemiFresh, kurva coverage) ke folder hasil.  
2. Menulis `evaluation_report.md` yang merangkum: metrik utama beserta interval kepercayaan, jenis error terbanyak, hasil kalibrasi dan ambang *confidence* terpilih, hasil SemiFresh, selisih performa per sumber dan pada foto nyata, hasil Stage 2 dan *end-to-end*, ukuran model, dan latensi.  
3. Menuliskan **daftar keterbatasan** (misalnya test set kecil, SemiFresh hanya 3 komoditas, data Stage 2 sintetis).  
4. Membuat **keputusan**: lulus kriteria yang disepakati, atau perlu perbaikan (data, augmentasi, kalibrasi, atau model). Sertakan rekomendasi spesifik untuk Anggota 2 dan 3\.  
5. Mengunci *random seed* dan versi model yang dievaluasi agar hasil dapat diulang.

**REASON:**

* **Evaluasi harus berujung pada keputusan**, bukan hanya kumpulan angka. Tim perlu tahu apakah model siap dipakai atau apa yang harus diperbaiki.  
* **Kriteria lulus sebaiknya disepakati sebelum melihat hasil** (misalnya target akurasi ≥ 75%, ditambah batas untuk macro-F1 dan *Rotten→Fresh error rate*), agar angka tidak disesuaikan setelah fakta.  
* **Daftar keterbatasan membuat laporan lebih kredibel** di depan dosen dan membantu tim hilir memahami risikonya.  
* **Keterulangan (seed dan versi model)** memungkinkan siapa pun memverifikasi hasil.