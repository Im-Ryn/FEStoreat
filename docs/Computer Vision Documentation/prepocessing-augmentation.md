# **Preprocessing & Augmentation**

**INPUT:** Folder data "Image Dataset Raw" (gambar dari Kaggle, Mendeley, Roboflow, dan sumber lain)

**OUTPUT:** 02\_image\_preprocessing.ipynb , preprocess.py , `dataset_processed.zip` (diunggah ke Google Drive bersama tim) 

Bisa Buat Belajar:

[Jenis Augmentasi Data Pada Computer Vision](https://medium.com/data-folks-indonesia/augmentasi-data-pada-computer-vision-45c5ebe10e8f)  

### **Augmentasi gambar**

1. **Transformasi geometris**: secara acak melakukan flip, crop, rotasi, stretching, dan zoom pada gambar. Anda perlu berhati-hati saat menerapkan banyak transformasi pada gambar yang sama, karena hal ini dapat menurunkan performa model.   
2. **Transformasi ruang warna**: ubah kanal warna RGB, kontras, dan kecerahan secara acak.  
3. **Filter kernel**: ubah ketajaman atau blur gambar secara acak. (Kurang Cocok)  
4. **Penghapusan acak (random erasing)**: hapus sebagian dari gambar awal.  
5. **Mencampur gambar**: memadukan dan mencampur beberapa gambar. 

### **Teknik lanjutan**

1. **Generative adversarial networks** (GAN): digunakan untuk menghasilkan titik data atau gambar baru. Tidak memerlukan data yang ada untuk menghasilkan data sintetis.   
2. **Neural Style Transfer**: serangkaian lapisan konvolusional yang dilatih untuk mendekonstruksi gambar dan memisahkan konteks serta gaya.

## **Ringkasan Langkah:**

- **Preprocessing Data Image:**  
1. Stratified Group Data Splitting (70% Train, 15% Val, 15% Test)   
2. Channel & Orientation Standardization (`RGB` & EXIF Fix)   
3. Spatial Resizing & Center Cropping   
4. Tensor Scaling & ImageNet Normalization   
5. Handling Class Imbalance (Pada *Train Set*)   
     
     
     
- **Augmentasi Data Train Image:**  
1. Geometric Transformations (Rotasi, Flipping, Cropping & Zooming, Translation & Shearing)  
2. Color Space & Lighting Adjustments (Brightness & Contrast / Color Jitter)  
 


## **Langkah Versi Lengkap** 

### **Langkah 1: *Stratified Group Data Splitting* (70% Train, 15% Val, 15% Test)**

**TASK:**

1. Membaca metadata.csv dari Anggota 1 dan memfilter hanya baris dengan role \== "main" (20 kelas utama Fresh\_\* dan Rotten\_\*).  
2. Membagi data ke dalam 3 partisi (**70% Train, 15% Validation, 15% Test**) menggunakan teknik *Stratified Group Split* dengan mengunci RANDOM\_SEED \= 42:  
   * **Stratified terhadap class:** Proporsi ke-20 kelas harus seimbang di setiap partisi.  
   * **Grouped terhadap group\_id:** Seluruh gambar yang memiliki group\_id sama (pasangan *near-duplicate* temuan EDA Langkah 3\) wajib masuk ke dalam satu partisi yang sama.  
3. Menyimpan daftar path file untuk masing-masing partisi (train, val, test, serta semi\_fresh\_eval) ke dalam berkas ml/data/splits.json.  
4. Menyalin atau mengorganisir gambar ke dalam struktur folder ml/data/processed/train/, ml/data/processed/val/, dan ml/data/processed/test/, lalu menampilkan grafik/tabel verifikasi jumlah gambar per kelas pasca-split.

**REASON:**

* **Dilakukan paling pertama untuk mencegah *Data Leakage*:** Pembagian data wajib dikunci sebelum menghitung statistik bobot kelas maupun menerapkan augmentasi agar informasi dari *Validation/Test Set* tidak bocor ke proses pelatihan.  
* **Menjaga kejujuran evaluasi lewat group\_id:** Jika foto asli masuk ke *Train* dan kembaran hasil *crop/rotate* dari dataset publik masuk ke *Test*, akurasi model akan terlihat tinggi secara palsu.  
* **splits.json menjamin konsistensi tim:** Memastikan **Anggota 3 (Training)** dan **Anggota 4 (Evaluasi)** melatih serta menguji model pada pembagian gambar yang 100% identik.

### **Langkah 2: *Channel & Orientation Standardization* (RGB & EXIF Fix)**

**TASK:**

1. Membuat fungsi pemuat gambar (*custom PIL loader* atau pembungkus di preprocess.py) yang menerapkan ImageOps.exif\_transpose(img) saat gambar dibuka.  
2. Menerapkan konversi eksplisit .convert("RGB") pada setiap objek gambar sebelum masuk ke rangkaian transformasi tensor PyTorch.  
3. Menguji fungsi tersebut pada sampel gambar berformat .png (RGBA 4 kanal), *palette* (P), dan *grayscale* (L) yang ditemukan pada audit EDA Langkah 2 untuk memastikan semuanya keluar sebagai citra 3 kanal.

**REASON:**

* **Mencegah *Runtime Error* dimensi kanal:** Arsitektur MobileNetV3-Small memiliki *layer* konvolusi pertama yang mengharapkan tepat 3 kanal warna (\[B, 3, 224, 224\]). Gambar .png dari Kaggle/Roboflow yang membawa kanal transparansi (RGBA \- 4 kanal) akan langsung menyebabkan *crash* jika tidak dikonversi dengan .convert("RGB").  
* **Menangani foto kamera HP yang terputar otomatis:** Foto dari kamera ponsel pengguna (anak kost) sering menyimpan metadata rotasi di header EXIF. Tanpa exif\_transpose, gambar bisa masuk ke model dalam keadaan terbalik $9{0}^{\circ }$ atau $18{0}^{\circ }$.

### **Langkah 3: *Spatial Resizing & Center Cropping* ($256\rightarrow 224$)**

**TASK:**

1. Menyusun pipeline ukuran spasial untuk **Validation Set, Test Set, dan Inference** menggunakan transforms.Resize(256) diikuti oleh transforms.CenterCrop(224).  
2. Memeriksa hasil potongan CenterCrop(224) pada sampel gambar beresolusi kecil ($100\times 100$) dan gambar dengan rasio aspek ekstrem (temuan EDA Langkah 5\) untuk memastikan objek utama makanan tidak terpotong habis di bagian pinggir.

**REASON:**

* **Menyeragamkan variasi resolusi mentah ($100\times 100$ s/d $512\times 512$):** Jaringan saraf tiruan membutuhkan ukuran matriks tensor yang seragam agar dapat diproses secara paralel di dalam *batch* (DataLoader).  
* **Menghindari distorsi bentuk (*stretching*):** Mengubah ukuran sisi terpendek ke 256 terlebih dahulu baru memotong bagian tengah 224×224 menjaga rasio aspek alami makanan (bentuk apel tetap bulat dan pisang tidak menjadi gepeng) dibandingkan memaksa Resize((224, 224)) secara langsung pada gambar persegi panjang.

### **Langkah 4: *Tensor Scaling & ImageNet Normalization***

**TASK:**

1. Mengonversi citra PIL berukuran $224\times 224$ menjadi PyTorch FloatTensor menggunakan transforms.ToTensor() (mengubah rentang piksel integer $[0,255]$ menjadi float $[0.0,1.0]$ dengan urutan dimensi \[C, H, W\]).  
2. Menerapkan transforms.Normalize(mean=\[0.485, 0.456, 0.406\], std=\[0.229, 0.224, 0.225\]).  
3. Membuat fungsi pembantu denormalize(tensor) di dalam notebook/modul agar gambar yang sudah menjadi tensor ternormalisasi dapat dikembalikan ke warna aslinya saat ingin divisualisasikan dengan matplotlib.

**REASON:**

* **Syarat mutlak *Transfer Learning* MobileNetV3-Small:** Karena tim menggunakan bobot *pretrained* dari ImageNet, distribusi nilai input piksel wajib disamakan dengan distribusi data saat MobileNetV3-Small pertama kali dilatih. Tanpa angka mean dan std ImageNet tersebut, ekstraksi fitur di *layer* awal akan kacau dan konvergensi *training* menjadi lambat.

### **Langkah 5: *Handling Class Imbalance* (Khusus pada *Train Set*)**

**TASK:**

1. Menghitung jumlah sampel gambar per kelas **hanya dari partisi Train Set (70%)** yang sudah terbentuk di Langkah 1\.  
2. Menghitung vektor bobot kelas terbalik (*inverse class frequency weights*) dengan rumus ${w}_{c}=\frac{{N}_{total\_train}}{K\times {N}_{c}}$ dan mengubahnya menjadi torch.FloatTensor.  
3. Menyediakan opsi fungsi pembuat WeightedRandomSampler untuk train\_loader di preprocess.py serta mengekspor tensor class\_weights agar siap dipanggil oleh nn.CrossEntropyLoss(weight=class\_weights) milik **Anggota 3 (Training)**.

**REASON:**

* **Mencegah model pilih kasih (*bias* ke kelas mayoritas):** Menindaklanjuti temuan *imbalance ratio* pada EDA Langkah 4, kelas dengan jumlah foto sedikit (misalnya daging sapi/ayam) akan diberi bobot penalti *loss* yang lebih besar atau peluang terambil lebih sering di setiap *batch*, sehingga model tetap akurat pada semua 20 kelas.  
* **Bebas kebocoran distribusi uji:** Bobot hanya dihitung dari Train Set karena dalam skenario dunia nyata kita tidak boleh mengintip jumlah proporsi data di Validation maupun Test Set.

### **Langkah 6: Augmentasi Data Latih — *Geometric Transformations***

**TASK:** Menerapkan transformasi geometri acak **khusus pada pipeline Train Set** (tidak boleh dipasang di Val/Test):

1. **Flipping:** transforms.RandomHorizontalFlip(p=0.5) dan transforms.RandomVerticalFlip(p=0.2).  
2. **Rotasi:** transforms.RandomRotation(degrees=15).  
3. **Cropping & Zooming Aman:** transforms.RandomResizedCrop(size=224, scale=(0.85, 1.0)).  
4. **Translation & Shearing Ringan:** transforms.RandomAffine(degrees=0, translate=(0.05, 0.05), shear=5).

**REASON:**

* **Simulasi sudut pengambilan foto pengguna nyata:** Pengguna aplikasi memotret bahan makanan di meja dapur atau di dalam kulkas dari berbagai sudut kemiringan dan jarak.  
* **Batas scale=(0.85, 1.0) melindungi indikator busuk di tepi objek:** Berdasarkan analisis risiko *crop* pada EDA Langkah 5, memotong terlalu dalam (misal scale=0.5) berisiko membuang bercak jamur atau memar yang justru hanya muncul di pinggiran buah/daging.

### **Langkah 7: Augmentasi Data Latih — *Color Space & Lighting Adjustments* (ColorJitter)**

**TASK:**

1. Menambahkan transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.1, hue=0.0) ke dalam pipeline Train Set.  
2. Memastikan parameter hue dikunci pada 0.0 (atau maksimal 0.02) dan saturation dijaga tetap rendah (0.1).

**REASON:**

* **Menjembatani *Domain Shift* pencahayaan kamar kost/kulkas:** Sesuai temuan EDA Langkah 6 & 7 serta spesifikasi Issue \#13, banyak foto dataset publik diambil di studio berlampu terang, sedangkan pengguna memotret di kamar kost yang redup atau lampu kulkas yang kekuningan. Variasi brightness dan contrast memaksa model tidak menghafal terangnya latar belakang (*shortcut learning*).  
* **Larangan mengubah hue demi menjaga kebenaran label kesegaran:** Warna adalah fitur utama penentu freshness\_score. Jika hue digeser secara acak, warna merah segar pada tomat/daging sapi (Fresh) dapat berubah menjadi kehijauan atau kecokelatan menyerupai kondisi busuk (Rotten), yang justru akan merusak pembelajaran model.

### **Langkah 8: Visualisasi *Before vs After* & Modularisasi ke ml/src/preprocess.py**

**TASK:**

1. Di dalam 02\_image\_preprocessing.ipynb, menampilkan grid visualisasi perbandingan gambar asli (*Before*) vs hasil 5 kali eksekusi augmentasi acak (*After*, setelah di-*denormalize*) untuk membuktikan gambar tetap terlihat realistis dan tanda busuk tidak hilang.  
2. Membungkus seluruh kode yang sudah teruji di notebook ke dalam modul ml/src/preprocess.py dengan fungsi standar yang bersih:  
   * get\_transforms(split="train" \| "val" \| "test")  
   * get\_dataloaders(data\_dir, batch\_size=32, num\_workers=2)  
   * preprocess\_single\_image(image\_bytes) *(khusus untuk dipakai langsung oleh inference.py di server FastAPI nanti)*.  
3. Menjalankan *unit test* singkat untuk memastikan ml/src/preprocess.py mengeluarkan tensor berukuran \[Batch, 3, 224, 224\] tanpa *runtime error* (sesuai syarat DoD Issue \#13).

**REASON:**

* **Bukti visual untuk laporan ML:** Dosen penguji dapat melihat langsung bahwa augmentasi yang diterapkan masuk akal secara domain pangan dan tidak merusak fitur visual makanan.  
* **Siap di-*import* oleh Anggota 3, 4, dan 5:** Dengan memisahkan logika ke dalam ml/src/preprocess.py, **Anggota 3 (train.py)**, **Anggota 4 (evaluate.py)**, dan **Anggota 5 (inference.py)** cukup memanggil satu fungsi yang sama tanpa menulis ulang kode transformasi, sehingga dijamin tidak ada perbedaan cara prapemrosesan antara tahap pelatihan dan tahap produksi di server FastAPI.

