"""
curate_deduplicate_raw.py
Skrip otomatis untuk mendeteksi dan memisahkan (karantina):
1. Gambar Grayscale / Edge-detection / Rusak
2. Gambar Duplikat Persis & Duplikat Rotasi/Flip (8-arah Perceptual Hash)
3. Gambar Hasil Augmentasi Zoom/Tilt/Brightness (MobileNetV3 Cosine Similarity)
"""

import argparse
import shutil
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
import imagehash
import torch
import torch.nn as nn
from torchvision import models, transforms
from tqdm import tqdm

# ==============================================================================
# KONFIGURASI PATH & THRESHOLD
# ==============================================================================
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "ml" / "data" / "raw" / "Image Dataset Raw"
QUARANTINE_DIR = PROJECT_ROOT / "ml" / "data" / "raw" / "Quarantine_Duplicates"

# True = Pindahkan duplikat ke folder Quarantine_Duplicates agar folder Raw bersih
# False = Hanya simulasi (hitung jumlah duplikat tanpa memindahkan file)
MOVE_DUPLICATES = True

HASH_HAMMING_THRESHOLD = 6       # Jarak pHash <= 6 dianggap kembar rotasi/flip
COSINE_SIM_THRESHOLD = 0.91      # Kemiripan fitur CNN >= 91% dianggap hasil augmentasi
MAX_UNIQUE_PER_CLASS = 1000      # Dinaikkan agar foto real-world tambahan tidak terpotong undersampling
MIN_IMAGE_DIMENSION_PX = 80      # Tolak thumbnail sangat kecil (< 80px)
MAX_ASPECT_RATIO = 3.5           # Tolak banner web ekstrem (> 3.5:1)


def _source_priority_sort_key(file_path: Path) -> tuple[int, str]:
    """Prioritaskan foto dunia nyata (realworld_* & agrifresh_*) dibanding studio Kaggle/Roboflow."""
    lower_name = file_path.name.lower()
    if lower_name.startswith("realworld_"):
        return (0, lower_name)
    if lower_name.startswith("agrifresh_"):
        return (1, lower_name)
    return (2, lower_name)


def is_grayscale_or_low_saturation(img_rgb: Image.Image) -> bool:
    """Deteksi apakah gambar hitam-putih (grayscale) atau sketsa edge-detection."""
    arr = np.asarray(img_rgb, dtype=np.float32)
    if arr.ndim != 3 or arr.shape[2] != 3:
        return True
    # Cek selisih antar channel R, G, B
    rg_diff = np.mean(np.abs(arr[:, :, 0] - arr[:, :, 1]))
    gb_diff = np.mean(np.abs(arr[:, :, 1] - arr[:, :, 2]))
    if rg_diff < 3.0 and gb_diff < 3.0:
        return True  # Gambar hitam-putih (R == G == B)
    return False


def compute_8way_phash(img_rgb: Image.Image):
    """Menghitung pHash untuk 8 orientasi (4 rotasi x 2 flip) agar tahan rotasi/flip Kaggle & Roboflow."""
    hashes = []
    for flip in [False, True]:
        base = ImageOps.mirror(img_rgb) if flip else img_rgb
        for angle in [0, 90, 180, 270]:
            rotated = base.rotate(angle, expand=True) if angle != 0 else base
            hashes.append(imagehash.phash(rotated))
    return hashes


def build_feature_extractor(device: torch.device):
    """Memakai MobileNetV3-Small Pretrained ImageNet untuk mengekstrak vektor fitur 576-dimensi."""
    weights = models.MobileNet_V3_Small_Weights.DEFAULT
    model = models.mobilenet_v3_small(weights=weights)
    # Buang classifier akhir, ambil hanya feature pooling
    feature_extractor = nn.Sequential(model.features, model.avgpool, nn.Flatten()).to(device)
    feature_extractor.eval()

    preprocess = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])
    return feature_extractor, preprocess


def curate_folder(
    class_dir: Path,
    extractor,
    preprocess,
    device: torch.device,
    quarantine_root: Path = QUARANTINE_DIR,
    move_duplicates: bool = MOVE_DUPLICATES,
    max_unique_per_class: int = MAX_UNIQUE_PER_CLASS,
):
    files = sorted(
        [
            p
            for p in class_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
        ],
        key=_source_priority_sort_key,
    )
    if not files:
        return 0, 0, 0

    kept_hashes = []       # Menyimpan representasi hash dari gambar unik yang dipertahankan
    kept_embeddings = []   # Menyimpan vektor fitur CNN (ternormalisasi L2) dari gambar unik
    kept_files = []

    quarantined_dup = 0
    quarantined_bad = 0

    q_class_dir = quarantine_root / class_dir.name
    if move_duplicates:
        q_class_dir.mkdir(parents=True, exist_ok=True)

    for file_path in tqdm(files, desc=f"Kurasi {class_dir.name:<18}", leave=False):
        try:
            with Image.open(file_path) as img:
                img_rgb = ImageOps.exif_transpose(img).convert("RGB")
        except Exception:
            # Gambar rusak / corrupted
            quarantined_bad += 1
            if move_duplicates:
                shutil.move(str(file_path), str(q_class_dir / f"CORRUPT_{file_path.name}"))
            continue

        # 0. Cek resolusi terlalu kecil atau rasio banner web ekstrem
        width_px, height_px = img_rgb.size
        aspect_ratio = max(width_px / max(1, height_px), height_px / max(1, width_px))
        if min(width_px, height_px) < MIN_IMAGE_DIMENSION_PX or aspect_ratio > MAX_ASPECT_RATIO:
            quarantined_bad += 1
            if move_duplicates:
                shutil.move(str(file_path), str(q_class_dir / f"BADSIZE_{file_path.name}"))
            continue

        # 1. Cek apakah gambar hitam-putih / edge detection
        if is_grayscale_or_low_saturation(img_rgb):
            quarantined_bad += 1
            if move_duplicates:
                shutil.move(str(file_path), str(q_class_dir / f"GRAYSCALE_{file_path.name}"))
            continue

        # 2. Cek Lapis 1: Duplikat Rotasi / Flip dengan 8-Way pHash
        orient_hashes = compute_8way_phash(img_rgb)
        primary_hash = orient_hashes[0]

        is_dup_hash = False
        for existing_h in kept_hashes:
            # Jika salah satu dari 8 arah rotasi/flip cocok dengan gambar yang sudah disimpan -> DUPLIKAT!
            if any((h - existing_h) <= HASH_HAMMING_THRESHOLD for h in orient_hashes):
                is_dup_hash = True
                break

        if is_dup_hash:
            quarantined_dup += 1
            if move_duplicates:
                shutil.move(str(file_path), str(q_class_dir / f"DUP_HASH_{file_path.name}"))
            continue

        # 3. Cek Lapis 2: Duplikat Augmentasi Miring/Zoom/Brightness via CNN Feature Similarity
        tensor_in = preprocess(img_rgb).unsqueeze(0).to(device)
        with torch.no_grad():
            feat = extractor(tensor_in).cpu().numpy()[0]
            feat_norm = feat / (np.linalg.norm(feat) + 1e-8)

        is_dup_cnn = False
        if kept_embeddings:
            # Hitung Cosine Similarity terhadap seluruh gambar unik di kelas ini
            sim_scores = np.dot(np.array(kept_embeddings), feat_norm)
            if np.max(sim_scores) >= COSINE_SIM_THRESHOLD:
                is_dup_cnn = True

        if is_dup_cnn:
            quarantined_dup += 1
            if move_duplicates:
                shutil.move(str(file_path), str(q_class_dir / f"DUP_AUG_{file_path.name}"))
            continue

        # 4. Cek Kuota Maksimal (Undersampling otomatis jika sudah mencapai batas)
        if len(kept_files) >= max_unique_per_class:
            quarantined_dup += 1
            if move_duplicates:
                shutil.move(str(file_path), str(q_class_dir / f"EXCESS_CAP_{file_path.name}"))
            continue

        # Lolos semua seleksi -> Gambar benar-benar UNIK dan BERSIH!
        kept_hashes.append(primary_hash)
        kept_embeddings.append(feat_norm)
        kept_files.append(file_path)

    return len(kept_files), quarantined_dup, quarantined_bad


def main():
    parser = argparse.ArgumentParser(description="Kurasi & Deduplikasi Otomatis Image Dataset Raw")
    parser.add_argument("--raw-dir", type=str, default=str(RAW_DIR))
    parser.add_argument("--quarantine-dir", type=str, default=str(QUARANTINE_DIR))
    parser.add_argument("--max-per-class", type=int, default=MAX_UNIQUE_PER_CLASS)
    parser.add_argument("--dry-run", action="store_true", help="Simulasi tanpa memindahkan file")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir)
    quarantine_dir = Path(args.quarantine_dir)
    move_files = not args.dry_run

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Memulai Kurasi & Deduplikasi Otomatis pada: {raw_dir}")
    print(f"Device Ekstraktor Fitur: {device.type.upper()} | Mode: {'PINDAH' if move_files else 'SIMULASI'}")
    print("=" * 75)

    extractor, preprocess = build_feature_extractor(device)
    class_dirs = sorted([d for d in raw_dir.iterdir() if d.is_dir()])

    summary = []
    for c_dir in class_dirs:
        kept, dup, bad = curate_folder(
            c_dir,
            extractor,
            preprocess,
            device,
            quarantine_root=quarantine_dir,
            move_duplicates=move_files,
            max_unique_per_class=args.max_per_class,
        )
        total_initial = kept + dup + bad
        summary.append((c_dir.name, total_initial, kept, dup, bad))
        print(f"✔ {c_dir.name:<18} | Awal: {total_initial:5d} -> Unik Bersih: {kept:4d} | Duplikat/Aug: {dup:5d} | Rusak/Gray: {bad:3d}")

    print("=" * 75)
    print(f"Selesai! Folder karantina:\n-> {quarantine_dir}")


if __name__ == "__main__":
    main()