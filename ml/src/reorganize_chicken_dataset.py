"""Modul khusus pengorganisasian dataset daging ayam (Chicken) tanpa augmentasi.

Modul ini memperbarui subfolder Fresh_Chicken, SemiFresh_Chicken, dan Rotten_Chicken
di dalam 'ml/data/raw/Image Dataset Raw/' menggunakan citra murni (raw non-augmented)
dari folder 'ml/data/raw/Chicken Meat Freshness Raw - Roboflow/'.
Subfolder untuk 9 komoditas pangan lainnya dibiarkan utuh tanpa perubahan.
"""

import os
import shutil
from pathlib import Path
from typing import Dict, List, Tuple
from concurrent.futures import ThreadPoolExecutor

# --- Konstanta Direktori & Konfigurasi Eksekusi ---
RAW_DATA_ROOT_DIRECTORY: Path = Path("ml/data/raw")
CHICKEN_RAW_SOURCE_DIRECTORY: Path = RAW_DATA_ROOT_DIRECTORY / "Chicken Meat Freshness Raw - Roboflow"
DESTINATION_DATASET_DIRECTORY: Path = RAW_DATA_ROOT_DIRECTORY / "Image Dataset Raw"
ALLOWED_IMAGE_EXTENSIONS: set[str] = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MAXIMUM_CONCURRENT_WORKERS: int = 16

# Daftar 3 subfolder target khusus komoditas daging ayam
TARGET_CHICKEN_FOLDERS: List[str] = [
    "Fresh_Chicken",
    "SemiFresh_Chicken",
    "Rotten_Chicken",
]


def create_extended_windows_path_string(standard_path: Path) -> str:
    """Mengubah path menjadi format extended Windows path (\\\\?\\) jika berjalan di Windows.

    Args:
        standard_path: Objek pathlib.Path yang akan dikonversi.

    Returns:
        String path absolut dengan prefix extended Windows untuk menangani MAX_PATH (>260 karakter).
    """
    # --- Konversi Path Absolut Berformat Extended ---
    # Di Windows, penanganan path panjang (>260 karakter) memerlukan prefix '\\?\'
    # agar tidak menimbulkan error FileNotFoundError atau WinError 3 saat proses copy.
    resolved_absolute_path_string: str = str(standard_path.resolve())
    if os.name == "nt" and not resolved_absolute_path_string.startswith("\\\\?\\"):
        return f"\\\\?\\{resolved_absolute_path_string}"
    return resolved_absolute_path_string


def clear_existing_chicken_destination_folders(
    destination_base_directory: Path,
    target_folder_names: List[str],
) -> Dict[str, int]:
    """Membersihkan seluruh file citra ayam versi lama di subfolder target.

    Args:
        destination_base_directory: Direktori basis Image Dataset Raw.
        target_folder_names: Daftar nama subfolder ayam yang akan dibersihkan.

    Returns:
        Dictionary berisi nama subfolder dan jumlah file lama yang berhasil dihapus.
    """
    deleted_files_summary: Dict[str, int] = {}

    # --- Pembersihan File Lama pada Subfolder Ayam ---
    # Menghapus citra lama yang berasal dari versi augmented agar data benar-benar bersih
    # sebelum citra raw non-augmented disalin. Direktori komoditas lain tetap aman dan tidak disentuh.
    for target_folder_name in target_folder_names:
        target_folder_path: Path = destination_base_directory / target_folder_name
        target_folder_path.mkdir(parents=True, exist_ok=True)

        existing_files_list: List[Path] = [
            file_item for file_item in target_folder_path.iterdir() if file_item.is_file()
        ]
        deleted_count: int = 0

        for existing_file_path in existing_files_list:
            extended_file_path_string: str = create_extended_windows_path_string(existing_file_path)
            try:
                os.remove(extended_file_path_string)
                deleted_count += 1
            except Exception as delete_error:
                print(f"Peringatan: Gagal menghapus file lama {existing_file_path.name}: {delete_error}")

        deleted_files_summary[target_folder_name] = deleted_count

    return deleted_files_summary


def collect_unaugmented_chicken_image_mappings(
    chicken_source_directory: Path,
) -> List[Tuple[Path, str, str]]:
    """Mengumpulkan pasangan file sumber citra raw ayam dan subfolder tujuannya.

    Args:
        chicken_source_directory: Direktori sumber 'Chicken Meat Freshness Raw - Roboflow'.

    Returns:
        Daftar tuple berisi (source_image_path, target_folder_name, source_identifier).
    """
    mapped_image_entries: List[Tuple[Path, str, str]] = []

    if not chicken_source_directory.exists():
        print(f"Error: Direktori sumber tidak ditemukan di {chicken_source_directory}")
        return mapped_image_entries

    # Pemetaan nama folder kelas bahasa Indonesia ke subfolder standar proyek
    class_name_translation_mapping: Dict[str, str] = {
        "segar": "Fresh_Chicken",
        "busuk setengah": "SemiFresh_Chicken",
        "busuk": "Rotten_Chicken",
    }

    # --- Pemindaian Partisi Train / Valid / Test ---
    # Memproses seluruh citra mentah dari folder train, valid, dan test
    for partition_subfolder in sorted(chicken_source_directory.iterdir()):
        if not partition_subfolder.is_dir():
            continue

        partition_name_label: str = partition_subfolder.name.lower()

        for class_subfolder in sorted(partition_subfolder.iterdir()):
            if not class_subfolder.is_dir():
                continue

            normalized_class_name: str = class_subfolder.name.lower().strip()
            target_subfolder_name: str | None = class_name_translation_mapping.get(normalized_class_name)

            if target_subfolder_name is None:
                continue

            # Prefix identifier untuk melacak partisi asal citra
            source_file_identifier: str = f"chicken_{partition_name_label}"

            for image_file_entry in class_subfolder.iterdir():
                if (
                    image_file_entry.is_file()
                    and image_file_entry.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
                ):
                    mapped_image_entries.append(
                        (image_file_entry, target_subfolder_name, source_file_identifier)
                    )

    return mapped_image_entries


def copy_single_chicken_image_task(
    copy_task_arguments: Tuple[Path, Path, str],
) -> bool:
    """Menyalin satu file citra ayam ke subfolder tujuan dengan penamaan yang terstandarisasi.

    Args:
        copy_task_arguments: Tuple berisi (source_file_path, target_directory_path, source_identifier).

    Returns:
        Boolean True jika berhasil disalin, False jika terjadi kesalahan.
    """
    source_file_path, target_directory_path, source_identifier = copy_task_arguments

    try:
        # --- Pembentukan Nama File Tujuan yang Bersih dan Unik ---
        # Menggunakan prefix 'chicken_{split}' untuk pelacakan partisi asal
        cleaned_file_stem: str = source_file_path.stem
        if len(cleaned_file_stem) > 80:
            cleaned_file_stem = cleaned_file_stem[:80]

        destination_file_name: str = f"{source_identifier}_{cleaned_file_stem}{source_file_path.suffix.lower()}"
        destination_file_path: Path = target_directory_path / destination_file_name

        source_extended_path_string: str = create_extended_windows_path_string(source_file_path)
        destination_extended_path_string: str = create_extended_windows_path_string(destination_file_path)

        # Salin file citra murni ke subfolder target
        shutil.copyfile(source_extended_path_string, destination_extended_path_string)
        return True
    except Exception as copy_exception_error:
        print(f"Peringatan: Gagal menyalin {source_file_path.name}: {copy_exception_error}")
        return False


def execute_chicken_dataset_reorganization() -> Dict[str, int]:
    """Menjalankan seluruh tahapan pembaruan dataset daging ayam non-augmented.

    Returns:
        Dictionary berisi nama subfolder target dan jumlah citra baru yang berhasil disalin.
    """
    print("=== MEMULAI PEMBARUAN DATASET CITRA AYAM NON-AUGMENTED ===")
    print(f"Sumber Data      : {CHICKEN_RAW_SOURCE_DIRECTORY.resolve()}")
    print(f"Direktori Target : {DESTINATION_DATASET_DIRECTORY.resolve()}\n")

    # --- Tahap 1: Pembersihan Citra Ayam Lama ---
    print("1. Membersihkan file citra ayam lama pada subfolder target...")
    cleanup_records = clear_existing_chicken_destination_folders(
        DESTINATION_DATASET_DIRECTORY,
        TARGET_CHICKEN_FOLDERS,
    )
    for folder_name, deleted_count in cleanup_records.items():
        print(f"   - {folder_name:<18}: {deleted_count:,} file lama dihapus.")

    # --- Tahap 2: Pengumpulan Citra Murni (Non-Augmented) ---
    print("\n2. Mengumpulkan citra raw non-augmented dari partisi train, valid, dan test...")
    mapped_chicken_entries = collect_unaugmented_chicken_image_mappings(CHICKEN_RAW_SOURCE_DIRECTORY)
    print(f"   Total citra raw yang dipetakan: {len(mapped_chicken_entries):,} citra.")

    # --- Tahap 3: Persiapan Argumen Penyalinan Citra ---
    copy_task_arguments_list: List[Tuple[Path, Path, str]] = []
    for source_file_path, target_subfolder_name, source_identifier in mapped_chicken_entries:
        target_folder_path: Path = DESTINATION_DATASET_DIRECTORY / target_subfolder_name
        copy_task_arguments_list.append((source_file_path, target_folder_path, source_identifier))

    # --- Tahap 4: Eksekusi Penyalinan Paralel Multi-Threading ---
    print(f"\n3. Menyalin citra secara paralel dengan {MAXIMUM_CONCURRENT_WORKERS} worker threads...")
    successful_copies_counter: int = 0

    with ThreadPoolExecutor(max_workers=MAXIMUM_CONCURRENT_WORKERS) as thread_pool_executor:
        task_results = list(
            thread_pool_executor.map(copy_single_chicken_image_task, copy_task_arguments_list)
        )
        successful_copies_counter = sum(1 for is_success in task_results if is_success)

    print(f"   Penyalinan selesai: {successful_copies_counter:,} dari {len(copy_task_arguments_list):,} citra berhasil.")

    # --- Tahap 5: Verifikasi Akhir Jumlah File di Subfolder Target ---
    verification_summary: Dict[str, int] = {}
    for folder_name in TARGET_CHICKEN_FOLDERS:
        folder_path: Path = DESTINATION_DATASET_DIRECTORY / folder_name
        total_counted_files: int = len(
            [file_entry for file_entry in folder_path.iterdir() if file_entry.is_file()]
        )
        verification_summary[folder_name] = total_counted_files

    return verification_summary


if __name__ == "__main__":
    reorganization_results = execute_chicken_dataset_reorganization()

    print("\n" + "=" * 55)
    print(f"{'Nama Subfolder Target':<25} | {'Jumlah Citra Baru':<15}")
    print("=" * 55)
    for target_folder, new_image_count in reorganization_results.items():
        print(f"{target_folder:<25} | {new_image_count:<15,}")
    print("=" * 55)
    print(f"Total Citra Ayam Murni    : {sum(reorganization_results.values()):,}")

