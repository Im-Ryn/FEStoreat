"""Modul pengorganisasian 10 komoditas pangan dari dataset raw ke Image Dataset Raw.

File ini memindai 4 kumpulan dataset raw (AgriFreshNET, Chicken Meat, Food Freshness Kaggle,
dan Meat Freshness Kaggle) untuk menyaring 10 jenis komoditas pangan yang dipilih,
kemudian mengelompokkannya ke dalam subfolder kesegaran terstandardisasi
(Fresh_[Komoditas], SemiFresh_[Komoditas], dan Rotten_[Komoditas]) di dalam
folder 'ml/data/raw/Image Dataset Raw/'.
"""

import argparse
import os
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor

# --- Konstanta Direktori & Konfigurasi Eksekusi ---
PROJECT_ROOT_DIRECTORY: Path = Path(__file__).resolve().parents[2]
RAW_DATA_ROOT_DIRECTORY: Path = PROJECT_ROOT_DIRECTORY / "ml" / "data" / "raw"
DESTINATION_DATASET_DIRECTORY: Path = RAW_DATA_ROOT_DIRECTORY / "Image Dataset Raw"
ALLOWED_IMAGE_EXTENSIONS: set[str] = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MAXIMUM_CONCURRENT_WORKERS: int = 16

# Daftar 10 komoditas pangan yang ditargetkan sesuai spesifikasi proyek
TARGET_FOOD_COMMODITIES: list[str] = [
    "Apple",
    "Banana",
    "Mango",
    "Orange",
    "Carrot",
    "Cucumber",
    "Potato",
    "Tomato",
    "Beef",
    "Chicken",
]


def create_extended_windows_path_string(standard_path: Path) -> str:
    """Mengubah path menjadi format extended Windows path (\\\\?\\) jika berjalan di Windows.

    Args:
        standard_path: Objek pathlib.Path yang akan dikonversi.

    Returns:
        String path absolut dengan prefix extended Windows untuk menangani MAX_PATH (>260 karakter).
    """
    # --- Konversi Path Absolut Berformat Extended ---
    # Di Windows, path yang melebihi 260 karakter akan menimbulkan WinError 3 jika tidak
    # menggunakan prefix '\\?\'. Pada sistem operasi non-Windows, path string dikembalikan apa adanya.
    resolved_absolute_path_string: str = str(standard_path.resolve())
    if os.name == "nt" and not resolved_absolute_path_string.startswith("\\\\?\\"):
        return f"\\\\?\\{resolved_absolute_path_string}"
    return resolved_absolute_path_string


def collect_agrifreshnet_image_mappings(
    agrifreshnet_base_directory: Path,
) -> List[Tuple[Path, str, str]]:
    """Mengumpulkan pasangan file sumber dan target folder dari dataset AgriFreshNET.

    Args:
        agrifreshnet_base_directory: Direktori folder dataset AgriFreshNET.

    Returns:
        Daftar tuple berisi (path_file_sumber, nama_folder_target, prefix_nama_file).
    """
    mapped_file_entries: List[Tuple[Path, str, str]] = []
    if not agrifreshnet_base_directory.exists():
        return mapped_file_entries

    # --- Pemindaian Subfolder AgriFreshNET ---
    # AgriFreshNET memiliki 24 folder kelas dengan anotasi 3 level kesegaran (Fresh, Semi fresh, Rotten).
    # Kita hanya mengambil 4 komoditas yang relevan dari 10 target: Banana, Cucumber, Orange, Tomato.
    for category_directory in sorted(agrifreshnet_base_directory.iterdir()):
        if not category_directory.is_dir():
            continue

        normalized_folder_name: str = category_directory.name.lower()
        selected_commodity_name: str | None = None

        if "banana" in normalized_folder_name:
            selected_commodity_name = "Banana"
        elif "cucumber" in normalized_folder_name:
            selected_commodity_name = "Cucumber"
        elif "orange" in normalized_folder_name:
            selected_commodity_name = "Orange"
        elif "tomato" in normalized_folder_name:
            selected_commodity_name = "Tomato"

        if selected_commodity_name is None:
            continue

        # Penentuan level kesegaran berdasarkan nama folder
        freshness_stage_prefix: str
        if "semi" in normalized_folder_name:
            freshness_stage_prefix = "SemiFresh"
        elif "fresh" in normalized_folder_name:
            freshness_stage_prefix = "Fresh"
        elif "rotten" in normalized_folder_name:
            freshness_stage_prefix = "Rotten"
        else:
            continue

        target_folder_name: str = f"{freshness_stage_prefix}_{selected_commodity_name}"
        source_identifier: str = f"agrifresh_{category_directory.name.replace(' ', '_')}"

        # Mengumpulkan semua file citra yang valid di dalam folder
        for image_file_path in category_directory.iterdir():
            if (
                image_file_path.is_file()
                and image_file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
            ):
                mapped_file_entries.append((image_file_path, target_folder_name, source_identifier))

    return mapped_file_entries


def collect_kaggle_food_image_mappings(
    kaggle_food_base_directory: Path,
) -> List[Tuple[Path, str, str]]:
    """Mengumpulkan pasangan file sumber dan target folder dari dataset Food Freshness Kaggle.

    Args:
        kaggle_food_base_directory: Direktori folder dataset Food Freshness Kaggle.

    Returns:
        Daftar tuple berisi (path_file_sumber, nama_folder_target, prefix_nama_file).
    """
    mapped_file_entries: List[Tuple[Path, str, str]] = []
    if not kaggle_food_base_directory.exists():
        return mapped_file_entries

    # Pemetaan nama folder komoditas di dataset Kaggle ke nama standar komoditas
    commodity_keyword_mapping: Dict[str, str] = {
        "apple": "Apple",
        "banana": "Banana",
        "carrot": "Carrot",
        "cucumber": "Cucumber",
        "mango": "Mango",
        "orange": "Orange",
        "potato": "Potato",
        "tomato": "Tomato",
    }

    # --- Pemindaian Folder Fresh dan Rotten di Kaggle ---
    # Memproses subfolder bertingkat (Fresh/FreshApple, Rotten/RottenApple, dst.)
    for freshness_partition_directory in sorted(kaggle_food_base_directory.iterdir()):
        if not freshness_partition_directory.is_dir():
            continue

        freshness_label_name: str = freshness_partition_directory.name  # "Fresh" atau "Rotten"

        for commodity_subfolder_directory in sorted(freshness_partition_directory.iterdir()):
            if not commodity_subfolder_directory.is_dir():
                continue

            folder_name_lowercase: str = commodity_subfolder_directory.name.lower()
            matched_commodity_name: str | None = None

            for keyword_key, target_value in commodity_keyword_mapping.items():
                if keyword_key in folder_name_lowercase:
                    matched_commodity_name = target_value
                    break

            if matched_commodity_name is None:
                continue

            target_folder_name: str = f"{freshness_label_name}_{matched_commodity_name}"
            source_identifier: str = f"kaggle_{freshness_label_name.lower()}"

            for image_file_path in commodity_subfolder_directory.iterdir():
                # Memfilter file valid dan mengabaikan anomali seperti .gif
                if (
                    image_file_path.is_file()
                    and image_file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
                ):
                    mapped_file_entries.append((image_file_path, target_folder_name, source_identifier))

    return mapped_file_entries


def collect_chicken_meat_image_mappings(
    chicken_meat_base_directory: Path,
) -> List[Tuple[Path, str, str]]:
    """Mengumpulkan pasangan file sumber dan target folder dari dataset Chicken Meat Roboflow.

    Args:
        chicken_meat_base_directory: Direktori folder dataset Chicken Meat Roboflow.

    Returns:
        Daftar tuple berisi (path_file_sumber, nama_folder_target, prefix_nama_file).
    """
    mapped_file_entries: List[Tuple[Path, str, str]] = []
    if not chicken_meat_base_directory.exists():
        return mapped_file_entries

    # Pemetaan label bahasa Indonesia Roboflow ke konvensi target folder
    freshness_translation_mapping: Dict[str, str] = {
        "segar": "Fresh_Chicken",
        "busuk setengah": "SemiFresh_Chicken",
        "busuk": "Rotten_Chicken",
    }

    # --- Pemindaian Partisi Train / Valid / Test ---
    # Menelusuri seluruh partisi data ayam mentah untuk diekstraksi ke target folder
    for split_partition_directory in sorted(chicken_meat_base_directory.iterdir()):
        if not split_partition_directory.is_dir():
            continue

        partition_name: str = split_partition_directory.name.lower()

        for class_directory in sorted(split_partition_directory.iterdir()):
            if not class_directory.is_dir():
                continue

            class_name_lowercase: str = class_directory.name.lower().strip()
            target_folder_name: str | None = freshness_translation_mapping.get(class_name_lowercase)

            if target_folder_name is None:
                continue

            source_identifier: str = f"chicken_{partition_name}"

            for image_file_path in class_directory.iterdir():
                if (
                    image_file_path.is_file()
                    and image_file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
                ):
                    mapped_file_entries.append((image_file_path, target_folder_name, source_identifier))

    return mapped_file_entries


def collect_beef_meat_image_mappings(
    meat_base_directory: Path,
) -> List[Tuple[Path, str, str]]:
    """Mengumpulkan pasangan file sumber dan target folder dari dataset Meat Freshness Kaggle.

    Args:
        meat_base_directory: Direktori folder dataset Meat Freshness Kaggle.

    Returns:
        Daftar tuple berisi (path_file_sumber, nama_folder_target, prefix_nama_file).
    """
    mapped_file_entries: List[Tuple[Path, str, str]] = []
    if not meat_base_directory.exists():
        return mapped_file_entries

    # --- Pemindaian Citra Daging Sapi (Beef) ---
    # Dataset Meat Freshness mengelompokkan kesegaran melalui prefix nama file:
    # FRESH -> Fresh_Beef, HALF -> SemiFresh_Beef, SPOILED -> Rotten_Beef
    for split_partition_directory in sorted(meat_base_directory.iterdir()):
        if not split_partition_directory.is_dir():
            continue

        partition_name: str = split_partition_directory.name.lower()

        for image_file_path in split_partition_directory.iterdir():
            if (
                not image_file_path.is_file()
                or image_file_path.suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS
            ):
                continue

            file_name_uppercase: str = image_file_path.name.upper()
            target_folder_name: str | None = None

            if file_name_uppercase.startswith("FRESH"):
                target_folder_name = "Fresh_Beef"
            elif file_name_uppercase.startswith("HALF"):
                target_folder_name = "SemiFresh_Beef"
            elif file_name_uppercase.startswith("SPOILED"):
                target_folder_name = "Rotten_Beef"

            if target_folder_name:
                source_identifier: str = f"beef_{partition_name}"
                mapped_file_entries.append((image_file_path, target_folder_name, source_identifier))

    return mapped_file_entries


def collect_scrapped_realworld_image_mappings(
    scrapped_base_directory: Path,
) -> List[Tuple[Path, str, str]]:
    """Mengumpulkan citra dunia nyata hasil kurasi scraping (Fresh_*, SemiFresh_*, Rotten_*)."""
    mapped_file_entries: List[Tuple[Path, str, str]] = []
    if not scrapped_base_directory.exists():
        return mapped_file_entries

    valid_prefixes: set[str] = {"Fresh", "SemiFresh", "Rotten"}
    valid_commodities: set[str] = set(TARGET_FOOD_COMMODITIES)

    for class_directory in sorted(scrapped_base_directory.iterdir()):
        if not class_directory.is_dir() or "_" not in class_directory.name:
            continue

        stage_prefix, commodity_name = class_directory.name.split("_", 1)
        if stage_prefix not in valid_prefixes or commodity_name not in valid_commodities:
            continue

        target_folder_name: str = f"{stage_prefix}_{commodity_name}"
        source_identifier: str = f"realworld_{stage_prefix.lower()}"

        for image_file_path in sorted(class_directory.iterdir()):
            if (
                image_file_path.is_file()
                and image_file_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
            ):
                mapped_file_entries.append((image_file_path, target_folder_name, source_identifier))

    return mapped_file_entries


def copy_single_image_file_task(
    copy_task_parameters: Tuple[Path, Path, str],
) -> bool:
    """Menyalin satu file citra ke direktori target dengan penamaan unik.

    Args:
        copy_task_parameters: Tuple berisi (source_file_path, target_directory_path, source_identifier).

    Returns:
        Boolean True jika berhasil disalin, False jika terjadi kegagalan.
    """
    source_file_path, target_directory_path, source_identifier = copy_task_parameters

    try:
        # --- Pembentukan Nama File Tujuan yang Unik dan Terkendali ---
        # Menambahkan prefix sumber dataset untuk menghindari tabrakan nama file antar dataset yang berbeda.
        # Jika nama file asli sangat panjang (>80 karakter), dipotong agar path total tetap aman di Windows.
        original_stem: str = source_file_path.stem
        if len(original_stem) > 80:
            original_stem = original_stem[:80]

        destination_file_name: str = f"{source_identifier}_{original_stem}{source_file_path.suffix.lower()}"
        destination_file_path: Path = target_directory_path / destination_file_name

        # Menggunakan format path string yang mendukung nama panjang di Windows
        source_extended_path_string: str = create_extended_windows_path_string(source_file_path)
        destination_extended_path_string: str = create_extended_windows_path_string(destination_file_path)

        # Salin file citra ke tujuan
        shutil.copyfile(source_extended_path_string, destination_extended_path_string)
        return True
    except Exception as copy_exception_error:
        print(f"Peringatan: Gagal menyalin {source_file_path.name}: {copy_exception_error}")
        return False


def resolve_default_scrapped_directory() -> Optional[Path]:
    """Mencari lokasi folder scrapped_image baik di ml/data/raw maupun di root workspace."""
    candidates: List[Path] = [
        RAW_DATA_ROOT_DIRECTORY / "scrapped_image",
        PROJECT_ROOT_DIRECTORY / "scrapped_image",
        PROJECT_ROOT_DIRECTORY.parent / "scrapped_image",
    ]
    for candidate_path in candidates:
        if candidate_path.exists() and candidate_path.is_dir():
            return candidate_path
    return None


def execute_dataset_organization_pipeline(
    scrapped_directory_override: Optional[Path] = None,
) -> Dict[str, int]:
    """Menjalankan seluruh tahapan seleksi dan pengelompokan 10 komoditas citra pangan.

    Returns:
        Dictionary berisi nama subfolder target dan jumlah citra yang berhasil disalin.
    """
    print("=== MEMULAI PIPELINE PENGELOMPOKAN 10 KOMODITAS IMAGE DATASET RAW ===")

    # --- Persiapan Direktori Induk Tujuan ---
    # Memastikan folder 'Image Dataset Raw' telah tersedia
    DESTINATION_DATASET_DIRECTORY.mkdir(parents=True, exist_ok=True)

    # Identifikasi path untuk setiap sumber raw data
    agrifreshnet_path: Path = RAW_DATA_ROOT_DIRECTORY / "AgriFreshNET Freshness and Shelf-Life Image Dataset - Mendeley"
    chicken_meat_path: Path = RAW_DATA_ROOT_DIRECTORY / "Chicken Meat Freshness Raw - Roboflow"
    kaggle_food_path: Path = RAW_DATA_ROOT_DIRECTORY / "Food Freshness Dataset - Kaggle"
    meat_path: Path = RAW_DATA_ROOT_DIRECTORY / "Meat Freshness Dataset - Kaggle"
    scrapped_path: Optional[Path] = scrapped_directory_override or resolve_default_scrapped_directory()

    # --- Pengumpulan Metadata Pemetaan Seluruh Sumber Citra ---
    # Membaca pasangan file dan subfolder target dari dataset publik + foto dunia nyata (scrapped_image)
    all_mapping_entries: List[Tuple[Path, str, str]] = []

    print("1. Mengumpulkan citra dari AgriFreshNET...")
    agrifresh_entries = collect_agrifreshnet_image_mappings(agrifreshnet_path)
    print(f"   Ditemukan {len(agrifresh_entries):,} citra.")
    all_mapping_entries.extend(agrifresh_entries)

    print("2. Mengumpulkan citra dari Food Freshness Kaggle...")
    kaggle_entries = collect_kaggle_food_image_mappings(kaggle_food_path)
    print(f"   Ditemukan {len(kaggle_entries):,} citra.")
    all_mapping_entries.extend(kaggle_entries)

    print("3. Mengumpulkan citra dari Chicken Meat Roboflow...")
    chicken_entries = collect_chicken_meat_image_mappings(chicken_meat_path)
    print(f"   Ditemukan {len(chicken_entries):,} citra.")
    all_mapping_entries.extend(chicken_entries)

    print("4. Mengumpulkan citra dari Meat Freshness Kaggle (Beef)...")
    beef_entries = collect_beef_meat_image_mappings(meat_path)
    print(f"   Ditemukan {len(beef_entries):,} citra.")
    all_mapping_entries.extend(beef_entries)

    if scrapped_path is not None:
        print(f"5. Mengumpulkan citra dunia nyata terkurasi dari '{scrapped_path}'...")
        scrapped_entries = collect_scrapped_realworld_image_mappings(scrapped_path)
        print(f"   Ditemukan {len(scrapped_entries):,} citra real-world.")
        all_mapping_entries.extend(scrapped_entries)
    else:
        print("5. Folder 'scrapped_image' tidak ditemukan, melewati sumber tambahan.")

    print(f"\nTotal akumulasi citra yang dipetakan: {len(all_mapping_entries):,} citra.")

    # --- Pembuatan Seluruh Subfolder Target ---
    # Mengumpulkan semua nama folder target unik dan membuatnya di disk
    unique_target_folder_names: set[str] = {
        target_folder for _, target_folder, _ in all_mapping_entries
    }
    print(f"Membuat {len(unique_target_folder_names)} subfolder target di '{DESTINATION_DATASET_DIRECTORY}'...")
    for target_folder_name in sorted(unique_target_folder_names):
        (DESTINATION_DATASET_DIRECTORY / target_folder_name).mkdir(parents=True, exist_ok=True)

    # --- Persiapan Tugas Penyalinan Citra ---
    copy_task_arguments: List[Tuple[Path, Path, str]] = []
    for source_file_path, target_folder_name, source_identifier in all_mapping_entries:
        target_folder_directory: Path = DESTINATION_DATASET_DIRECTORY / target_folder_name
        copy_task_arguments.append((source_file_path, target_folder_directory, source_identifier))

    # --- Eksekusi Penyalinan Paralel Multi-Threading ---
    # Memanfaatkan ThreadPoolExecutor agar proses I/O disk berjalan cepat dan efisien
    print(f"\nMenyalin citra secara paralel menggunakan {MAXIMUM_CONCURRENT_WORKERS} worker threads...")
    successful_copies_counter: int = 0

    with ThreadPoolExecutor(max_workers=MAXIMUM_CONCURRENT_WORKERS) as thread_executor:
        execution_results = list(
            thread_executor.map(copy_single_image_file_task, copy_task_arguments)
        )
        successful_copies_counter = sum(1 for is_success in execution_results if is_success)

    print(f"Penyalinan selesai: {successful_copies_counter:,} dari {len(copy_task_arguments):,} citra berhasil.")

    # --- Verifikasi Akhir Jumlah File per Subfolder Target ---
    distribution_result_summary: Dict[str, int] = {}
    for target_folder_name in sorted(unique_target_folder_names):
        folder_directory_path: Path = DESTINATION_DATASET_DIRECTORY / target_folder_name
        counted_files_total: int = len(
            [file_item for file_item in folder_directory_path.iterdir() if file_item.is_file()]
        )
        distribution_result_summary[target_folder_name] = counted_files_total

    return distribution_result_summary


if __name__ == "__main__":
    cli_parser = argparse.ArgumentParser(description="Pengelompokan 10 komoditas Image Dataset Raw")
    cli_parser.add_argument(
        "--scrapped-dir",
        type=str,
        default=None,
        help="Path opsional ke folder scrapped_image hasil kurasi real-world.",
    )
    parsed_args = cli_parser.parse_args()
    override_path = Path(parsed_args.scrapped_dir) if parsed_args.scrapped_dir else None
    folder_distribution_results = execute_dataset_organization_pipeline(
        scrapped_directory_override=override_path,
    )

    print("\n" + "=" * 55)
    print(f"{'Nama Subfolder Target':<25} | {'Jumlah Citra':<12}")
    print("=" * 55)
    for folder_name, image_count in folder_distribution_results.items():
        print(f"{folder_name:<25} | {image_count:<12,}")
    print("=" * 55)
    print(f"Total Keseluruhan Citra : {sum(folder_distribution_results.values()):,}")

