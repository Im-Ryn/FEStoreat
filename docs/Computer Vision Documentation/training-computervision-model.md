# **Computer Vision Model Training (MobileNetV3-Small)**

**INPUT:** Folder Data “Train” , modelNetV3-small  ,

**OUTPUT:** 03\_train\_mobilenetv3.ipynb , train.py , mobilenetv3\_best.pt (di google drive)

Bisa Buat Belajar:

[Understanding and Implementing MobileNetV3 \| by Rishabh Singh \| Medium](https://medium.com/@RobuRishabh/understanding-and-implementing-mobilenetv3-422bd0bdfb5a) 

[mobilenet\_v3\_small — Torchvision main documentation](https://docs.pytorch.org/vision/main/models/generated/torchvision.models.mobilenet_v3_small.html) 

[Give me 31 minutes, I will make PyTorch click forever](https://youtu.be/K1ksiPHfgVs?si=aUA532aJMKZPE_Ju)

| import torchimport torch.nn as nnimport torch.optim as optimfrom torchvision import datasets, transforms, modelsfrom torch.utils.data import DataLoader\# 1\. Hardware Configurationdevice \= torch.device("cuda" if torch.cuda.is\_available() else "cpu")\# 2\. Data Pipeline with Augmentations tailored for texture/color variationsdata\_transforms \= {    'train': transforms.Compose(\[        transforms.Resize((224, 224)),        transforms.RandomHorizontalFlip(),        transforms.RandomVerticalFlip(),        transforms.RandomRotation(20),        transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),        transforms.ToTensor(),        transforms.Normalize(\[0.485, 0.456, 0.406\], \[0.229, 0.224, 0.225\])    \]),    'val': transforms.Compose(\[        transforms.Resize((224, 224)),        transforms.ToTensor(),        transforms.Normalize(\[0.485, 0.456, 0.406\], \[0.229, 0.224, 0.225\])    \]),}\# Load Datasets (Assuming standard structure: dataset/train/fresh, dataset/train/rotten, etc.)image\_datasets \= {    'train': datasets.ImageFolder('dataset/train', data\_transforms\['train'\]),    'val': datasets.ImageFolder('dataset/val', data\_transforms\['val'\])}dataloaders \= {    x: DataLoader(image\_datasets\[x\], batch\_size=32, shuffle=True, num\_workers=4)    for x in \['train', 'val'\]}num\_classes \= len(image\_datasets\['train'\].classes) \# e.g., \['fresh', 'stale', 'rotten'\]\# 3\. Model Architecture Construction\# Load MobileNetV3-Small with pre-trained weights from ImageNetmodel \= models.mobilenet\_v3\_small(weights=models.MobileNetV3\_Small\_Weights.DEFAULT)\# Modify the classifier head for your target food itemsin\_features \= model.classifier\[3\].in\_featuresmodel.classifier\[3\] \= nn.Linear(in\_features, num\_classes)model \= model.to(device)\# 4\. Optimization Configurationcriterion \= nn.CrossEntropyLoss()\# AdamW or Adam are preferred for handling weight adjustment efficientlyoptimizer \= optim.AdamW(model.parameters(), lr=0.001, weight\_decay=1e-4)scheduler \= optim.lr\_scheduler.ReduceLROnPlateau(optimizer, mode='min', patience=2, factor=0.1)\# 5\. Training Loop Routinedef train\_model(model, criterion, optimizer, scheduler, num\_epochs=15):    best\_acc \= 0.0        for epoch in range(num\_epochs):        print(f'Epoch {epoch+1}/{num\_epochs}')        print('-' \* 10)                for phase in \['train', 'val'\]:            if phase \== 'train':                model.train()            else:                model.eval()                            running\_loss \= 0.0            running\_corrects \= 0                        for inputs, labels in dataloaders\[phase\]:                inputs, labels \= inputs.to(device), labels.to(device)                                optimizer.zero\_grad()                                with torch.set\_grad\_enabled(phase \== 'train'):                    outputs \= model(inputs)                    \_, preds \= torch.max(outputs, 1)                    loss \= criterion(outputs, labels)                                        if phase \== 'train':                        loss.backward()                        optimizer.step()                                        running\_loss \+= loss.item() \* inputs.size(0)                running\_corrects \+= torch.sum(preds \== labels.data)                            epoch\_loss \= running\_loss / len(image\_datasets\[phase\])            epoch\_acc \= running\_corrects.double() / len(image\_datasets\[phase\])                        print(f'{phase.capitalize()} Loss: {epoch\_loss:.4f} Acc: {epoch\_acc:.4f}')                        if phase \== 'val':                scheduler.step(epoch\_loss)                if epoch\_acc \> best\_acc:                    best\_acc \= epoch\_acc                    torch.save(model.state\_dict(), 'best\_freshness\_model.pth')                        print(f'Best Val Accuracy: {best\_acc:4f}')    return model\# Initialize training executiontrained\_model \= train\_model(model, criterion, optimizer, scheduler, num\_epochs=15) |
| :---- |

## **Ringkasan Langkah:**

1. Load Data Train & Validation (via DataLoader & WeightedSampler)   
2. Penentuan *Hyperparameter* & Setup *Device* (GPU/CPU)   
3. Inisiasi Model `MobileNetV3-Small` & Modifikasi *Classifier Head* (20 Kelas)  
4. Optimization Setup (`CrossEntropyLoss` dengan *class weights*, *Optimizer* `AdamW`, & *Scheduler*)   
5. Training Loop & Validation per Epoch (Fase Train & Eval)   
6. Penyimpanan Model Terbaik (*Model Checkpoint* & *Early Stopping*)   
   

## **Langkah Versi Lengkap**

### **Langkah 1: *Load Data Train & Validation***

**TASK:** 

Mengambil data pelatihan dan validasi menggunakan PyTorch DataLoader, memasangkan WeightedRandomSampler (dari Anggota 2\) pada *train loader* untuk menangani *class imbalance*, serta mengatur ukuran *batch* (batch\_size \= 32 atau 64).

**REASON:** 

Memastikan model menerima data dalam bentuk *batch* yang stabil, adil terhadap kelas minoritas, dan menggunakan transformasi yang tepat (augmentasi aktif di *train*, non-augmentasi di *val*).

### **Langkah 2: Penentuan *Hyperparameter* & Setup *Device***

**TASK:** 

Menetapkan konfigurasi awal seperti *Learning Rate* ($1\times 1{0}^{-4}$), jumlah maksimal *Epoch* ($15--25$), serta mendeteksi perangkat keras secara otomatis (cuda untuk GPU, mps untuk Mac, atau cpu).

**REASON:** 

Memastikan proses pelatihan berjalan optimal sesuai spesifikasi perangkat keras tim tanpa terjadi *out-of-memory* (OOM).

### **Langkah 3: Inisiasi Model MobileNetV3-Small & Modifikasi *Classifier Head***

**TASK:** 

Memuat arsitektur MobileNetV3-Small dengan bobot prarilis ImageNet (weights=MobileNetV3\_Small\_Weights.DEFAULT), lalu mengubah *layer* klasifikasi paling akhir (*classifier head*) agar menghasilkan keluaran tepat **20 kelas** (Fresh\_\* dan Rotten\_\* untuk 10 komoditas MVP).

**REASON:** 

Memanfaatkan *Transfer Learning* agar model tidak belajar mengenali garis/tepi dari nol (mempercepat konvergensi), sekaligus menyesuaikan jumlah kategori output dengan kebutuhan klasifikasi komoditas makanan kita.

### **Langkah 4: *Optimization Setup* (Loss, Optimizer, & Scheduler)**

**TASK:**

* Menggunakan nn.CrossEntropyLoss(weight=class\_weights) untuk menangani bobot kelas.  
  * Menggunakan *optimizer* torch.optim.AdamW yang stabil untuk jaringan MobileNet.  
  * Memasang *scheduler* (ReduceLROnPlateau atau CosineAnnealingLR) untuk menurunkan *learning rate* secara bertahap.

**REASON:**

Kombinasi ini merupakan standar industri (*best practice*) untuk pelatihan CNN ringan agar proses penurunan *loss* berjalan mulus dan akurasi model dapat mencapai titik optimal tertinggi tanpa terjebak di *local minima*.

### **Langkah 5: *Training Loop & Validation* per Epoch**

**TASK:** 

Menuliskan perulangan utama pelatihan: model masuk ke mode model.train() untuk memperbarui bobot via *backpropagation*, lalu beralih ke mode model.eval() (torch.no\_grad()) di akhir setiap *epoch* untuk menghitung *Validation Loss* dan *Validation Accuracy* pada val\_loader.

**REASON:** 

Memisahkan fase belajar dan fase uji di setiap putaran waktu (*epoch*) memungkinkan kita memantau apakah model mengalami *overfitting* (akurasi train naik tapi akurasi val turun).

### **Langkah 6: Mekanisme Penyimpanan Model Terbaik (*Model Checkpoint*)**

**TASK:** 

Membandingkan akurasi validasi pada epoch berjalan dengan rekor tertinggi sebelumnya. Jika akurasi meningkat, simpan bobot model saat itu ke ml/models/checkpoints/mobilenetv3\_best.pt.

**REASON:**

Menjamin bahwa file bobot model yang diserahkan ke **Anggota 4 (Evaluasi)** dan **Anggota 5 (Integrasi FastAPI)** adalah versi yang paling cerdas, bukan hasil pelatihan di epoch terakhir yang mungkin sudah mengalami *overfitting*.