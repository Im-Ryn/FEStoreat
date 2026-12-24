"""Modul pembagian dataset terstratifikasi (Stratified Splitting) dan pemindahan ke ml/data/processed.

Modul ini membagi 20 kelas utama (Fresh_* dan Rotten_*) ke dalam partisi:
- Train: 70%
- Validation: 15%
- Test: 15%
dengan mengunci RANDOM_SEED = 42 untuk menjamin reproduktibilitas penuh.
Citra dengan label SemiFresh_* dipisahkan secara khusus ke partisi 'semi_fresh_eval'
untuk keperluan pengujian dan validasi skor kesegaran kontinu (0.40 - 0.70).
Seluruh metadata pembagian disimpan ke 'ml/data/splits.json'.
"""

import json
import os
import random
import re
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple
from concurrent.futures import ThreadPoolExecutor

# --- Konstanta Konfigurasi Splitting & Direktori ---
RANDOM_SEED_VALUE: int = 42
TRAIN_SET_RATIO: float = 0.70
VALIDATION_SET_RATIO: float = 0.15
TEST_SET_RATIO: float = 0.15
MAXIMUM_CONCURRENT_WORKERS: int = 16

PROJECT_ROOT_DIRECTORY: Path = Path(__file__).resolve().parents[2]
RAW_IMAGE_DATASET_ROOT_DIRECTORY: Path = PROJECT_ROOT_DIRECTORY / "ml" / "data" / "raw" / "Image Dataset Raw"
PROCESSED_DATASET_ROOT_DIRECTORY: Path = PROJECT_ROOT_DIRECTORY / "ml" / "data" / "processed"
SPLITS_METADATA_JSON_FILE_PATH: Path = PROJECT_ROOT_DIRECTORY / "ml" / "data" / "splits.json"
ALLOWED_IMAGE_EXTENSIONS: set[str] = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

_AGRIFRESH_AUG_PATTERN = re.compile(r"^(agrifresh_.+?)_aug_\d+_(.+)$", re.IGNORECASE)
_ROBOFLOW_HASH_PATTERN = re.compile(r"^(.+?)\.rf\.[0-9a-f]{16,}$", re.IGNORECASE)


def create_extended_windows_path_string(standard_file_path: Path) -> str:
    """Mengubah path menjadi format extended Windows path (\\\\?\\) jika berjalan di Windows.

    Args:
        standard_file_path: Objek pathlib.Path yang akan dikonversi.

    Returns:
        String path absolut dengan prefix extended Windows untuk menangani MAX_PATH (>260 karakter).
    """
    # --- Konversi Path Absolut Berformat Extended ---
    # Di Windows, penanganan path panjang (>260 karakter) memerlukan prefix '\\?\'
    # agar tidak menimbulkan error FileNotFoundError atau WinError 3 saat proses copy.
    resolved_absolute_path_string: str = str(standard_file_path.resolve())
    if os.name == "nt" and not resolved_absolute_path_string.startswith("\\\\?\\"):
        return f"\\\\?\\{resolved_absolute_path_string}"
    return resolved_absolute_path_string


def collect_raw_dataset_class_files(
    raw_dataset_base_directory: Path,
) -> Tuple[Dict[str, List[Path]], Dict[str, List[Path]]]:
    """Memindai seluruh subfolder di Image Dataset Raw dan memisahkan kelas utama vs evaluasi.

    Args:
        raw_dataset_base_directory: Direktori basis Image Dataset Raw.

    Returns:
        Tuple berisi dua dictionary: (main_classes_dictionary, evaluation_classes_dictionary).
    """
    main_classes_dictionary: Dict[str, List[Path]] = {}
    evaluation_classes_dictionary: Dict[str, List[Path]] = {}

    for subfolder_entry in sorted(raw_dataset_base_directory.iterdir()):
        if not subfolder_entry.is_dir():
            continue

        folder_name_string: str = subfolder_entry.name
        valid_contained_images: List[Path] = [
            image_file_path
            for image_file_path in subfolder_entry.iterdir()
            if image_file_path.is_file()
            and image_file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
        ]

        if folder_name_string.startswith("SemiFresh"):
            evaluation_classes_dictionary[folder_name_string] = valid_contained_images
        else:
            main_classes_dictionary[folder_name_string] = valid_contained_images

    return main_classes_dictionary, evaluation_classes_dictionary


def extract_image_group_id(image_path: Path) -> str:
    """Mengekstrak ID grup foto induk untuk mencegah kebocoran near-duplicate antar Train/Val/Test.

    Menangani pola augmentasi bawaan dataset publik:
    1. Roboflow: 'chicken_train_s12_jpg.rf.858709f7...' -> grup 'rf::chicken_s12_jpg'
    2. AgriFreshNET: 'agrifresh_..._aug_100_IMG_20251123_105620' -> grup 'agrifresh::img_20251123_105620'
    """
    stem_text: str = image_path.stem.strip()

    roboflow_match = _ROBOFLOW_HASH_PATTERN.match(stem_text)
    if roboflow_match:
        normalized_base = re.sub(
            r"_(train|valid|val|test)_", "_", roboflow_match.group(1), flags=re.IGNORECASE
        )
        return f"rf::{normalized_base.lower()}"

    agrifresh_match = _AGRIFRESH_AUG_PATTERN.match(stem_text)
    if agrifresh_match:
        return f"agrifresh::{agrifresh_match.group(2).lower()}"

    return f"file::{stem_text.lower()}"


def perform_stratified_split_on_class(
    image_paths_collection: List[Path],
    random_seed_value: int,
) -> Tuple[List[Path], List[Path], List[Path]]:
    """Membagi citra satu kelas menjadi Train (70%), Val (15%), Test (15%) secara Group-Aware.

    Seluruh citra yang berbagi group_id sama wajib masuk ke partisi yang sama
    agar tidak terjadi data leakage antara train dan val/test.
    """
    grouped_paths: Dict[str, List[Path]] = defaultdict(list)
    for single_path in sorted(image_paths_collection):
        grouped_paths[extract_image_group_id(single_path)].append(single_path)

    group_keys: List[str] = sorted(grouped_paths.keys())
    random_generator = random.Random(random_seed_value)
    random_generator.shuffle(group_keys)

    total_images_in_class: int = len(image_paths_collection)
    target_val_count: int = (
        max(1, int(round(total_images_in_class * VALIDATION_SET_RATIO)))
        if total_images_in_class >= 3
        else 0
    )
    target_test_count: int = (
        max(1, int(round(total_images_in_class * TEST_SET_RATIO)))
        if total_images_in_class >= 3
        else 0
    )

    train_partition_slice: List[Path] = []
    validation_partition_slice: List[Path] = []
    test_partition_slice: List[Path] = []

    for idx, group_key in enumerate(group_keys):
        members = grouped_paths[group_key]
        remaining_groups = len(group_keys) - idx
        if len(test_partition_slice) < target_test_count and remaining_groups > 2:
            test_partition_slice.extend(members)
        elif len(validation_partition_slice) < target_val_count and remaining_groups > 1:
            validation_partition_slice.extend(members)
        else:
            train_partition_slice.extend(members)

    return train_partition_slice, validation_partition_slice, test_partition_slice


def copy_single_image_to_processed_destination(
    copy_task_parameters: Tuple[Path, Path],
) -> bool:
    """Menyalin satu file citra ke lokasi partisi tujuan di ml/data/processed.

    Args:
        copy_task_parameters: Tuple berisi (source_path, destination_path).

    Returns:
        Boolean True jika berhasil disalin, False jika terjadi kegagalan.
    """
    source_image_path, destination_image_path = copy_task_parameters

    try:
        source_extended_path_string: str = create_extended_windows_path_string(source_image_path)
        destination_extended_path_string: str = create_extended_windows_path_string(destination_image_path)

        shutil.copyfile(source_extended_path_string, destination_extended_path_string)
        return True
    except Exception as copy_exception_error:
        print(f"Peringatan: Gagal menyalin {source_image_path.name}: {copy_exception_error}")
        return False


def execute_stratified_split_and_data_organization() -> Dict[str, Any]:
    """Menjalankan seluruh tahapan pembagian data dan pengorganisasian ke folder processed.

    Returns:
        Dictionary ringkasan jumlah citra per partisi dan per kelas.
    """
    print("=== MEMULAI STRATIFIED DATA SPLITTING (70% TRAIN, 15% VAL, 15% TEST) ===")
    print(f"Sumber Data Asli : {RAW_IMAGE_DATASET_ROOT_DIRECTORY.resolve()}")
    print(f"Direktori Target : {PROCESSED_DATASET_ROOT_DIRECTORY.resolve()}")
    print(f"Random Seed      : {RANDOM_SEED_VALUE}\n")

    # --- Tahap 1: Pengumpulan File Sumber ---
    main_classes_dict, eval_classes_dict = collect_raw_dataset_class_files(
        RAW_IMAGE_DATASET_ROOT_DIRECTORY
    )
    print(f"1. Terdeteksi {len(main_classes_dict)} kelas utama (Fresh & Rotten) dan {len(eval_classes_dict)} kelas evaluasi (SemiFresh).")

    # Struktur penyimpanan metadata splits.json
    splits_metadata_storage: Dict[str, Any] = {
        "metadata": {
            "random_seed": RANDOM_SEED_VALUE,
            "split_ratios": {
                "train": TRAIN_SET_RATIO,
                "val": VALIDATION_SET_RATIO,
                "test": TEST_SET_RATIO,
            },
            "description": "Group-aware stratified train/val/test split across 20 main classes + 70/15/15 semi_fresh_train/val/eval split",
        },
        "train": {},
        "val": {},
        "test": {},
        "semi_fresh_train": {},
        "semi_fresh_val": {},
        "semi_fresh_eval": {},
    }

    copy_tasks_argument_list: List[Tuple[Path, Path]] = []
    class_distribution_statistics: Dict[str, Dict[str, int]] = {}

    # --- Tahap 2: Pembagian Terstratifikasi untuk 20 Kelas Utama ---
    print("\n2. Melakukan Stratified Split pada 20 kelas utama...")
    for class_folder_name, image_path_list in sorted(main_classes_dict.items()):
        train_images, val_images, test_images = perform_stratified_split_on_class(
            image_path_list,
            RANDOM_SEED_VALUE,
        )

        class_distribution_statistics[class_folder_name] = {
            "total": len(image_path_list),
            "train": len(train_images),
            "val": len(val_images),
            "test": len(test_images),
        }

        # Simpan path relatif ke splits_metadata_storage
        splits_metadata_storage["train"][class_folder_name] = [
            f"train/{class_folder_name}/{single_path.name}" for single_path in train_images
        ]
        splits_metadata_storage["val"][class_folder_name] = [
            f"val/{class_folder_name}/{single_path.name}" for single_path in val_images
        ]
        splits_metadata_storage["test"][class_folder_name] = [
            f"test/{class_folder_name}/{single_path.name}" for single_path in test_images
        ]

        # Buat direktori tujuan pada folder processed
        for partition_key, partition_images in [
            ("train", train_images),
            ("val", val_images),
            ("test", test_images),
        ]:
            target_class_directory: Path = (
                PROCESSED_DATASET_ROOT_DIRECTORY / partition_key / class_folder_name
            )
            target_class_directory.mkdir(parents=True, exist_ok=True)

            for image_path_item in partition_images:
                destination_file_path: Path = target_class_directory / image_path_item.name
                copy_tasks_argument_list.append((image_path_item, destination_file_path))

    # --- Tahap 3: Pembagian Group-Aware 70/15/15 untuk Kelas SemiFresh ---
    # 70% semi_fresh_train (soft-target learning 0.5/0.5), 15% semi_fresh_val (kalibrasi temperatur),
    # 15% semi_fresh_eval (held-out murni untuk evaluasi jujur Langkah 8).
    print("3. Membagi kelas SemiFresh (70% semi_fresh_train, 15% semi_fresh_val, 15% semi_fresh_eval)...")
    for eval_class_name, eval_image_paths in sorted(eval_classes_dict.items()):
        sf_train_imgs, sf_val_imgs, sf_eval_imgs = perform_stratified_split_on_class(
            eval_image_paths,
            RANDOM_SEED_VALUE,
        )

        for sf_partition_key, sf_partition_images in [
            ("semi_fresh_train", sf_train_imgs),
            ("semi_fresh_val", sf_val_imgs),
            ("semi_fresh_eval", sf_eval_imgs),
        ]:
            splits_metadata_storage[sf_partition_key][eval_class_name] = [
                f"{sf_partition_key}/{eval_class_name}/{single_path.name}"
                for single_path in sf_partition_images
            ]
            sf_target_directory: Path = (
                PROCESSED_DATASET_ROOT_DIRECTORY / sf_partition_key / eval_class_name
            )
            sf_target_directory.mkdir(parents=True, exist_ok=True)

            for eval_image_path in sf_partition_images:
                destination_file_path = sf_target_directory / eval_image_path.name
                copy_tasks_argument_list.append((eval_image_path, destination_file_path))

    # --- Tahap 4: Eksekusi Penyalinan Paralel Multi-Threading ---
    total_files_to_copy_count: int = len(copy_tasks_argument_list)
    print(f"\n4. Menyalin {total_files_to_copy_count:,} citra secara paralel dengan {MAXIMUM_CONCURRENT_WORKERS} worker threads...")

    successful_copy_count: int = 0
    with ThreadPoolExecutor(max_workers=MAXIMUM_CONCURRENT_WORKERS) as thread_executor:
        execution_results = list(
            thread_executor.map(
                copy_single_image_to_processed_destination, copy_tasks_argument_list
            )
        )
        successful_copy_count = sum(1 for is_success in execution_results if is_success)

    print(f"   Penyalinan selesai: {successful_copy_count:,} dari {total_files_to_copy_count:,} citra berhasil dipindahkan.")

    # --- Tahap 5: Menyimpan Metadata splits.json ---
    print(f"\n5. Menyimpan metadata partisi ke {SPLITS_METADATA_JSON_FILE_PATH}...")
    SPLITS_METADATA_JSON_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(SPLITS_METADATA_JSON_FILE_PATH, "w", encoding="utf-8") as splits_file_handle:
        json.dump(splits_metadata_storage, splits_file_handle, indent=2, ensure_ascii=False)
    print("   Berkas splits.json berhasil disimpan.")

    # --- Tahap 6: Rekapitulasi Statistik ---
    total_train_images = sum(statistics["train"] for statistics in class_distribution_statistics.values())
    total_val_images = sum(statistics["val"] for statistics in class_distribution_statistics.values())
    total_test_images = sum(statistics["test"] for statistics in class_distribution_statistics.values())
    total_sf_train = sum(len(v) for v in splits_metadata_storage["semi_fresh_train"].values())
    total_sf_val = sum(len(v) for v in splits_metadata_storage["semi_fresh_val"].values())
    total_sf_eval = sum(len(v) for v in splits_metadata_storage["semi_fresh_eval"].values())
    total_semi_fresh_images = total_sf_train + total_sf_val + total_sf_eval

    return {
        "class_statistics": class_distribution_statistics,
        "totals": {
            "train": total_train_images,
            "val": total_val_images,
            "test": total_test_images,
            "semi_fresh_train": total_sf_train,
            "semi_fresh_val": total_sf_val,
            "semi_fresh_eval": total_sf_eval,
            "grand_total": total_train_images + total_val_images + total_test_images + total_semi_fresh_images,
        },
    }


if __name__ == "__main__":
    split_summary_results = execute_stratified_split_and_data_organization()

    print("\n" + "=" * 65)
    print(f"{'Nama Kelas (20 Kelas Utama)':<25} | {'Total':<7} | {'Train':<7} | {'Val':<7} | {'Test':<7}")
    print("=" * 65)
    for class_name, counts in split_summary_results["class_statistics"].items():
        print(
            f"{class_name:<25} | {counts['total']:<7,} | {counts['train']:<7,} | {counts['val']:<7,} | {counts['test']:<7,}"
        )
    print("=" * 65)
    totals = split_summary_results["totals"]
    print(f"{'TOTAL 20 KELAS UTAMA':<25} | {totals['train']+totals['val']+totals['test']:<7,} | {totals['train']:<7,} | {totals['val']:<7,} | {totals['test']:<7,}")
    print(f"{'TOTAL SEMI-FRESH EVAL':<25} | {totals['semi_fresh_eval']:<7,} | (Khusus evaluasi kesegaran kontinu)")
    print(f"{'GRAND TOTAL CITRA PROCESSED':<25} | {totals['grand_total']:<7,}")
    print("=" * 65)

