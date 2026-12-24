# ML Service (FastAPI)

Service internal yang dipanggil oleh backend Ktor untuk dua tahap prediksi:
1. **Klasifikasi gambar** (MobileNetV3-Small) → jenis bahan makanan.
2. **Regresi masa simpan** (XGBoost) → perkiraan hari untuk freezer, chiller, dan pantry.

Endpoint utama:
- `GET  /internal/v1/health`
- `POST /internal/v1/predictions/predict-image` (multipart, field `image`, JPEG/PNG/WEBP, maks. 5 MB)

## File model (wajib, tidak ada di Git)

File `.pt` dan `.joblib` di-gitignore. **Minta link Drive tim ke ML designer**, lalu simpan dengan nama dan lokasi persis seperti ini:

```text
ml/models/checkpoints/mobilenetv3_best_collab.pt
ml/models/artifacts/shelflife_regressor.joblib
```

> Catatan: file dari ML designer bisa bernama `mobilenetv3_best.pt`. Simpan (atau salin) dengan nama `mobilenetv3_best_collab.pt`, karena nama itulah yang dicari oleh `inference.py`.

Model baru dimuat saat **request predict pertama**, bukan saat server start. Jadi log "berhasil dimuat" baru muncul setelah foto pertama dikirim.

## Cara 1: Docker (disarankan, tanpa conda)

Jalankan dari root repo:

```text
docker build -t storeat-ml ./ml
```

cmd:
```text
docker run --rm -p 8000:8000 -v "%cd%\ml\models:/app/ml/models:ro" storeat-ml
```

PowerShell:
```text
docker run --rm -p 8000:8000 -v "${PWD}\ml\models:/app/ml/models:ro" storeat-ml
```

Model tidak disalin ke image. Folder `ml/models` dipasang sebagai volume read-only, jadi kalau model diganti, **tidak perlu build ulang**. Cukup restart container.

## Cara 2: Manual dengan conda (untuk pengembangan)

```text
conda create -n storeat-ml python=3.11.9
conda activate storeat-ml
pip install -r ml/requirements.txt
```

Jalankan dari **root repo** (bukan dari folder `ml/`), karena kode meng-import `ml.src.preprocess`:

```text
uvicorn ml.src.inference:app --host 0.0.0.0 --port 8000
```

## Cara QA menjalankan semua service

Dari root repo, setelah file model sudah ada di tempatnya:

```text
docker compose --profile ml up --build
```

Ini menyalakan tiga container: `db`, `backend` (port 8080), dan `ml` (port 8000). Cek statusnya dengan `docker compose ps`. Container `ml` harus berstatus `(healthy)`.

- `docker compose up` **tanpa** `--profile ml` hanya menyalakan `db` dan `backend` (ini yang dipakai CI). Predict akan membalas **503** karena service ML tidak ada.
- Pakai Uvicorn manual (Cara 2) sambil backend tetap di Docker: set `ML_SERVICE_URL=http://host.docker.internal:8000` sebelum `docker compose up`.

## Aturan untuk developer ML

- `requirements.txt` = semua paket (training, notebook, test).
- `requirements-serve.txt` = **hanya** paket yang dibutuhkan server, dipakai oleh `Dockerfile`.
- **Kalau menambah import baru di `inference.py` atau `preprocess.py`, tambahkan juga paketnya ke `requirements-serve.txt`** dengan versi yang sama seperti di `requirements.txt`. Kalau tidak, container akan gagal dengan `ModuleNotFoundError`.
- Kalau `inference.py` mulai membaca file baru dari `ml/data/`, tambahkan `COPY` untuk file itu di `Dockerfile` (saat ini hanya `labels.json`).
