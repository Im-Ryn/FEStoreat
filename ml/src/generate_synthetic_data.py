"""Generator dataset sintetis (24.000 baris) untuk melatih model regresi masa simpan (Tahap 2).

Alur besar file ini:
1. Membaca aturan durasi simpan standar (FoodKeeper/StillTasty) dari `labels.json`.
2. Mensimulasikan suhu penyimpanan realistis (92% normal + 8% suhu anomali/kulkas bermasalah).
3. Menghitung target sisa hari (`estimated_days_left`) memakai rumus fisika Q10, noise realistis,
   dan aturan keamanan pangan ketat (daging >= 10°C atau makanan busuk = 0 hari).
4. Membagi data secara adil (stratified) ke Train 70%, Val 15%, Test 15%, lalu menyimpan ke CSV.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

# Impor konstanta fisika pangan dari satu sumber kebenaran (tabular_preprocess.py) agar tidak duplikat
from ml.src.tabular_preprocess import (
    ANIMAL_DANGER_ZONE_TEMP_CELSIUS,
    HIGH_RISK_ANIMAL_CATEGORIES,
    IDEAL_STORAGE_TEMPERATURE_CELSIUS,
    Q10_CATEGORY_COEFFICIENTS,
    ROTTEN_FRESHNESS_THRESHOLD,
    TEMPERATURE_FACTOR_CLIP_BOUNDS,
    normalize_storage_location,
)

# --- Parameter Simulasi Data Sintetis ---
DEFAULT_ANOMALY_RATE: float = 0.08
DEFAULT_NOISE_STD_DEV: float = 0.08
NOISE_CLIP_LOWER_BOUND: float = -0.25
NOISE_CLIP_UPPER_BOUND: float = 0.25
DEFAULT_DECAY_POWER_EXPONENT: float = 1.10
DEFAULT_ROTTEN_THRESHOLD: float = ROTTEN_FRESHNESS_THRESHOLD
MAX_TRIANGULAR_DEVIATION_RATIO: float = 0.10

# Format: (normal_mean, normal_std, normal_min, normal_max, anomaly_min, anomaly_max) dalam °C
TEMPERATURE_SAMPLING_PROFILES: Dict[str, Tuple[float, float, float, float, float, float]] = {
    "chiller": (4.0, 1.2, 1.0, 7.0, 7.5, 14.0),
    "freezer": (-18.0, 1.5, -22.0, -14.0, -13.5, -5.0),
    "pantry": (28.0, 2.0, 23.0, 33.0, 33.5, 38.0),
}

OUTPUT_CSV_COLUMNS: List[str] = [
    "commodity",
    "category",
    "storage_location",
    "storage_temp",
    "baseline_duration",
    "freshness_score",
    "estimated_days_left",
]


def load_shelflife_reference_data(reference_filepath: Path) -> pd.DataFrame:
    """Membaca tabel aturan durasi simpan dari `labels.json` atau CSV, lalu menormalisasi 'room' -> 'pantry'.

    Args:
        reference_filepath: Path ke file `labels.json` atau `shelflife_lookup.csv`.

    Returns:
        DataFrame berisi 30 skenario acuan (10 bahan makanan x 3 lokasi simpan).
    """
    if not reference_filepath.exists():
        raise FileNotFoundError(f"Berkas acuan tidak ditemukan di: {reference_filepath.resolve()}.")

    # --- 1. Baca dari JSON (Single Source of Truth: labels.json) ---
    if reference_filepath.suffix.lower() == ".json":
        labels_payload: Dict[str, Any] = json.loads(reference_filepath.read_text(encoding="utf-8"))
        scenario_records: List[Dict[str, Any]] = []

        for commodity_name, commodity_info in labels_payload.get("commodity_metadata", {}).items():
            category_name: str = str(commodity_info.get("category", "General"))
            for raw_location, rules in commodity_info.get("storage_rules", {}).items():
                scenario_records.append(
                    {
                        "commodity": commodity_name,
                        "category": category_name,
                        "storage_location": normalize_storage_location(raw_location),
                        "storage_temp": float(rules["storage_temp"]),
                        "baseline_min_days": float(rules["baseline_min_days"]),
                        "baseline_max_days": float(rules["baseline_max_days"]),
                        "baseline_mid_days": float(rules["baseline_mid_days"]),
                        "is_recommended": bool(rules["is_recommended"]),
                    }
                )
        return pd.DataFrame(scenario_records)

    # --- 2. Baca dari CSV & Seragamkan Nama Lokasi ---
    reference_dataframe: pd.DataFrame = pd.read_csv(reference_filepath)
    reference_dataframe["storage_location"] = reference_dataframe["storage_location"].map(
        normalize_storage_location
    )
    return reference_dataframe


def load_shelflife_lookup_table(lookup_csv_filepath: Path) -> pd.DataFrame:
    """Alias kompatibilitas mundur untuk `load_shelflife_reference_data`.

    Args:
        lookup_csv_filepath: Path ke file `shelflife_lookup.csv` atau `labels.json`.

    Returns:
        DataFrame tabel acuan terstandarisasi.
    """
    return load_shelflife_reference_data(lookup_csv_filepath)


def calculate_q10_temperature_factor(
    storage_temp: float,
    storage_location: str,
    commodity_category: str,
) -> float:
    """Menghitung faktor pengali umur simpan berdasarkan rumus fisika suhu Q10.

    Setiap suhu naik 10°C di atas suhu ideal, pembusukan makin cepat sebesar faktor Q10
    (sehingga sisa hari berkurang secara eksponensial).

    Args:
        storage_temp: Suhu penyimpanan aktual (°C).
        storage_location: Lokasi simpan ('chiller', 'freezer', atau 'pantry').
        commodity_category: Kategori bahan ('Meat', 'Poultry', 'Fruit', 'Vegetable', dll).

    Returns:
        Faktor pengali umur simpan yang sudah dibatasi (clipped) agar tetap realistis.
    """
    location_key: str = normalize_storage_location(storage_location)
    ideal_temp: float = IDEAL_STORAGE_TEMPERATURE_CELSIUS.get(location_key, 28.0)
    q10_coeff: float = Q10_CATEGORY_COEFFICIENTS.get(
        commodity_category, Q10_CATEGORY_COEFFICIENTS["default"]
    )

    temp_deviation: float = float(storage_temp) - ideal_temp
    raw_factor: float = float(q10_coeff ** (-temp_deviation / 10.0))
    lower_bound, upper_bound = TEMPERATURE_FACTOR_CLIP_BOUNDS.get(location_key, (0.35, 1.30))
    return float(np.clip(raw_factor, lower_bound, upper_bound))


def sample_realistic_storage_temperature(
    storage_location: str,
    numpy_random_generator: np.random.Generator,
    anomaly_rate: float = DEFAULT_ANOMALY_RATE,
) -> float:
    """Menghasilkan 1 sampel suhu acak realistis (92% suhu harian normal + 8% suhu ekstrem/anomali).

    Args:
        storage_location: Lokasi simpan ('chiller', 'freezer', atau 'pantry').
        numpy_random_generator: Generator angka acak NumPy yang terkunci seed-nya.
        anomaly_rate: Peluang terjadinya kondisi anomali (default: 0.08 atau 8%).

    Returns:
        Nilai suhu simulasi dalam derajat Celsius (°C).
    """
    location_key: str = normalize_storage_location(storage_location)
    profile_key: str = next(
        (key for key in ("chiller", "freezer") if key in location_key),
        "pantry",
    )
    normal_mean, normal_std, normal_min, normal_max, anomaly_min, anomaly_max = (
        TEMPERATURE_SAMPLING_PROFILES[profile_key]
    )

    # 8% sampel disimulasikan di suhu ekstrem (misal pintu kulkas tidak rapat atau cuaca panas)
    if numpy_random_generator.random() < anomaly_rate:
        return float(numpy_random_generator.uniform(anomaly_min, anomaly_max))

    sampled_temp: float = float(numpy_random_generator.normal(loc=normal_mean, scale=normal_std))
    return float(np.clip(sampled_temp, normal_min, normal_max))


def calculate_target_shelf_life_days(
    sampled_baseline_duration_days: float,
    simulated_freshness_score: float,
    is_storage_condition_recommended: bool,
    temperature_adjustment_factor: float,
    random_noise_factor: float,
    commodity_category: str = "General",
    storage_temperature_celsius: float = 4.0,
    decay_power_exponent: float = DEFAULT_DECAY_POWER_EXPONENT,
    rotten_threshold_score: float = DEFAULT_ROTTEN_THRESHOLD,
) -> int:
    """Menghitung label target sisa hari (`estimated_days_left`) dengan aturan keamanan pangan.

    Args:
        sampled_baseline_duration_days: Durasi biologis internal (hari) dari sampling Triangular.
        simulated_freshness_score: Skor kesegaran simulasi (0.00 - 1.00).
        is_storage_condition_recommended: Apakah lokasi simpan ini dianjurkan.
        temperature_adjustment_factor: Faktor pengali suhu dari rumus Q10.
        random_noise_factor: Variasi acak (noise) lingkungan nyata.
        commodity_category: Kategori komoditas untuk cek zona bahaya hewani.
        storage_temperature_celsius: Suhu penyimpanan aktual (°C).
        decay_power_exponent: Pangkat kurva penurunan umur simpan (default: 1.10).
        rotten_threshold_score: Batas bawah skor kesegaran dianggap busuk (default: 0.30).

    Returns:
        Bilangan bulat estimasi sisa hari (>= 0).
    """
    # --- 1. Aturan Rem Pengaman Mutlak (Wajib 0 Hari) ---
    # Daging/unggas di suhu >= 10°C, lokasi terlarang (baseline <= 0 seperti Beef/Chicken pantry
    # dan Cucumber freezer), serta bahan busuk (< 0.30) wajib menghasilkan 0 hari.
    # Catatan: `is_storage_condition_recommended` tidak lagi memaksa 0 hari agar komoditas dengan
    # baseline > 0 (seperti Carrot & Cucumber di pantry) tetap konsisten dengan FoodKeeper & labels.json.
    is_animal_danger: bool = (
        commodity_category in HIGH_RISK_ANIMAL_CATEGORIES
        and storage_temperature_celsius >= ANIMAL_DANGER_ZONE_TEMP_CELSIUS
    )
    if (
        is_animal_danger
        or sampled_baseline_duration_days <= 0.0
        or simulated_freshness_score < rotten_threshold_score
    ):
        return 0

    # --- 2. Hitung Penurunan Umur Simpan Non-Linear + Faktor Suhu Q10 + Noise ---
    normalized_freshness: float = (simulated_freshness_score - rotten_threshold_score) / (
        1.00 - rotten_threshold_score
    )
    remaining_days: float = (
        sampled_baseline_duration_days
        * (normalized_freshness**decay_power_exponent)
        * temperature_adjustment_factor
        * (1.00 + random_noise_factor)
    )
    return max(0, int(round(remaining_days)))


def generate_synthetic_shelf_life_dataset(
    lookup_reference_dataframe: pd.DataFrame,
    samples_per_scenario_count: int = 800,
    random_seed_integer: int = 42,
) -> pd.DataFrame:
    """Menghasilkan dataset sintetis lengkap tanpa kebocoran data (anti data leakage).

    Catatan anti-leakage:
    - Target `estimated_days_left` dihitung memakai variasi biologis acak (±10% sekitar `mid`),
      tetapi kolom input `baseline_duration` di CSV tetap diisi `baseline_mid_days` agar sesuai
      dengan kondisi produksi (saat sistem hanya tahu angka acuan standar, bukan variasi internal).

    Args:
        lookup_reference_dataframe: DataFrame skenario acuan dari `labels.json` atau CSV.
        samples_per_scenario_count: Jumlah baris yang dibuat per skenario (default: 800).
        random_seed_integer: Kunci angka acak agar hasil selalu bisa diulang persis (default: 42).

    Returns:
        DataFrame sintetis lengkap berisi 7 kolom standar `OUTPUT_CSV_COLUMNS`.
    """
    rng: np.random.Generator = np.random.default_rng(random_seed_integer)
    generated_records: List[Dict[str, Any]] = []

    for _, scenario in lookup_reference_dataframe.iterrows():
        commodity_name: str = str(scenario["commodity"])
        category_name: str = str(scenario["category"])
        location_name: str = normalize_storage_location(scenario["storage_location"])

        min_days: float = float(scenario["baseline_min_days"])
        max_days: float = float(scenario["baseline_max_days"])
        mid_days: float = float(scenario["baseline_mid_days"])
        is_recommended: bool = bool(scenario["is_recommended"])

        # --- 1. Buat Variasi Biologis Internal (Capped Triangular ±10% dari mid_days) ---
        eff_min: float = max(min_days, mid_days * (1.0 - MAX_TRIANGULAR_DEVIATION_RATIO))
        eff_max: float = min(max_days, mid_days * (1.0 + MAX_TRIANGULAR_DEVIATION_RATIO))
        if eff_min < eff_max:
            internal_baselines: np.ndarray = rng.triangular(
                left=eff_min,
                mode=float(np.clip(mid_days, eff_min, eff_max)),
                right=eff_max,
                size=samples_per_scenario_count,
            )
        else:
            internal_baselines = np.full(samples_per_scenario_count, mid_days, dtype=np.float64)

        # --- 2. Bangkitkan N Baris Data untuk Skenario Ini ---
        for sample_index in range(samples_per_scenario_count):
            # Dibulatkan lebih dulu agar angka fitur di CSV 100% konsisten dengan cek guardrail target
            sampled_temp: float = round(
                sample_realistic_storage_temperature(location_name, rng, DEFAULT_ANOMALY_RATE), 1
            )
            temp_factor: float = calculate_q10_temperature_factor(sampled_temp, location_name, category_name)
            freshness_score: float = round(float(rng.uniform(0.00, 1.00)), 3)
            noise_factor: float = float(
                np.clip(rng.normal(0.00, DEFAULT_NOISE_STD_DEV), NOISE_CLIP_LOWER_BOUND, NOISE_CLIP_UPPER_BOUND)
            )

            target_days: int = calculate_target_shelf_life_days(
                sampled_baseline_duration_days=float(internal_baselines[sample_index]),
                simulated_freshness_score=freshness_score,
                is_storage_condition_recommended=is_recommended,
                temperature_adjustment_factor=temp_factor,
                random_noise_factor=noise_factor,
                commodity_category=category_name,
                storage_temperature_celsius=sampled_temp,
            )

            generated_records.append(
                {
                    "commodity": commodity_name,
                    "category": category_name,
                    "storage_location": location_name,
                    "storage_temp": sampled_temp,
                    "baseline_duration": round(mid_days, 1),
                    "freshness_score": freshness_score,
                    "estimated_days_left": target_days,
                }
            )

    return pd.DataFrame(generated_records)[OUTPUT_CSV_COLUMNS]


def split_synthetic_dataset_by_scenario(
    full_synthetic_dataframe: pd.DataFrame,
    train_split_ratio: float = 0.70,
    validation_split_ratio: float = 0.15,
    test_split_ratio: float = 0.15,
    random_seed_integer: int = 42,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Membagi dataset secara adil (stratified) agar tiap skenario terwakili di Train, Val, dan Test.

    Args:
        full_synthetic_dataframe: DataFrame dataset sintetis utuh.
        train_split_ratio: Proporsi data latih (default: 0.70).
        validation_split_ratio: Proporsi data validasi (default: 0.15).
        test_split_ratio: Proporsi data uji (default: 0.15).
        random_seed_integer: Kunci pengacak pembagian data.

    Returns:
        Tuple berisi (training_dataframe, validation_dataframe, testing_dataframe).
    """
    ratio_sum: float = train_split_ratio + validation_split_ratio + test_split_ratio
    if not np.isclose(ratio_sum, 1.00):
        raise ValueError(f"Total rasio split harus bernilai 1.0, saat ini: {ratio_sum}")

    shuffled_dataframe: pd.DataFrame = full_synthetic_dataframe.sample(
        frac=1.0, random_state=random_seed_integer
    ).reset_index(drop=True)

    train_indices: List[int] = []
    val_indices: List[int] = []
    test_indices: List[int] = []

    for _, group_dataframe in shuffled_dataframe.groupby(["commodity", "storage_location"]):
        indices: List[int] = group_dataframe.index.tolist()
        train_cut: int = int(len(indices) * train_split_ratio)
        val_cut: int = int(len(indices) * (train_split_ratio + validation_split_ratio))

        train_indices.extend(indices[:train_cut])
        val_indices.extend(indices[train_cut:val_cut])
        test_indices.extend(indices[val_cut:])

    return (
        shuffled_dataframe.loc[train_indices].reset_index(drop=True),
        shuffled_dataframe.loc[val_indices].reset_index(drop=True),
        shuffled_dataframe.loc[test_indices].reset_index(drop=True),
    )


def build_generator_configuration_metadata(
    synthetic_dataset_dataframe: pd.DataFrame,
    training_dataframe: pd.DataFrame,
    validation_dataframe: pd.DataFrame,
    testing_dataframe: pd.DataFrame,
    total_scenarios_count: int,
    samples_per_scenario: int,
    random_seed: int,
) -> Dict[str, Any]:
    """Menyusun dictionary metadata konfigurasi generator untuk disimpan ke `generator_config.json`.

    Args:
        synthetic_dataset_dataframe: DataFrame utuh dataset sintetis.
        training_dataframe: Partisi data latih (70%).
        validation_dataframe: Partisi data validasi (15%).
        testing_dataframe: Partisi data uji (15%).
        total_scenarios_count: Jumlah skenario acuan.
        samples_per_scenario: Jumlah sampel per skenario.
        random_seed: Kunci acak yang digunakan.

    Returns:
        Dictionary metadata konfigurasi siap simpan ke JSON.
    """
    return {
        "random_seed": random_seed,
        "samples_per_scenario": samples_per_scenario,
        "total_scenarios_count": total_scenarios_count,
        "total_samples_count": len(synthetic_dataset_dataframe),
        "split_counts": {
            "train": len(training_dataframe),
            "val": len(validation_dataframe),
            "test": len(testing_dataframe),
        },
        "baseline_feature_strategy": "baseline_mid_days_only",
        "max_triangular_deviation_ratio": MAX_TRIANGULAR_DEVIATION_RATIO,
        "anomaly_rate": DEFAULT_ANOMALY_RATE,
        "noise_std_dev": DEFAULT_NOISE_STD_DEV,
        "q10_coefficients": Q10_CATEGORY_COEFFICIENTS,
        "formula_parameters": {
            "rotten_threshold": DEFAULT_ROTTEN_THRESHOLD,
            "decay_power_exponent": DEFAULT_DECAY_POWER_EXPONENT,
            "max_triangular_deviation_ratio": MAX_TRIANGULAR_DEVIATION_RATIO,
            "noise_std_dev": DEFAULT_NOISE_STD_DEV,
            "noise_clip_range": [NOISE_CLIP_LOWER_BOUND, NOISE_CLIP_UPPER_BOUND],
            "animal_danger_zone_temp_celsius": ANIMAL_DANGER_ZONE_TEMP_CELSIUS,
            "temperature_factor_clip_bounds": {
                loc: list(bounds) for loc, bounds in TEMPERATURE_FACTOR_CLIP_BOUNDS.items()
            },
        },
    }


def _run_dataset_sanity_checks(synthetic_dataframe: pd.DataFrame) -> None:
    """Memastikan dataset hasil simulasi bebas nilai salah & 100% patuh aturan keamanan pangan.

    Args:
        synthetic_dataframe: Dataset sintetis yang baru dibangkitkan.
    """
    assert list(synthetic_dataframe.columns) == OUTPUT_CSV_COLUMNS, "Skema kolom tidak sesuai!"
    assert int((synthetic_dataframe["estimated_days_left"] < 0).sum()) == 0, "Ditemukan hari negatif!"
    assert int(synthetic_dataframe.isna().sum().sum()) == 0, "Ditemukan nilai kosong (NaN)!"

    unique_locations = set(synthetic_dataframe["storage_location"].unique().tolist())
    assert unique_locations.issubset({"pantry", "chiller", "freezer"}), (
        f"Lokasi tidak standar: {unique_locations}"
    )

    animal_danger_mask: pd.Series = (
        synthetic_dataframe["category"].isin(HIGH_RISK_ANIMAL_CATEGORIES)
        & (synthetic_dataframe["storage_temp"] >= ANIMAL_DANGER_ZONE_TEMP_CELSIUS)
    )
    if animal_danger_mask.any():
        assert int(synthetic_dataframe.loc[animal_danger_mask, "estimated_days_left"].max()) == 0, (
            "Daging/unggas pada suhu >= 10°C wajib 0 hari!"
        )

    rotten_mask: pd.Series = synthetic_dataframe["freshness_score"] < DEFAULT_ROTTEN_THRESHOLD
    if rotten_mask.any():
        assert int(synthetic_dataframe.loc[rotten_mask, "estimated_days_left"].max()) == 0, (
            "Bahan busuk (< 0.30) wajib 0 hari!"
        )


def execute_full_synthetic_generation_pipeline(
    reference_file_path: Path,
    output_directory_path: Path,
    samples_per_scenario: int = 800,
    random_seed: int = 42,
) -> None:
    """Menjalankan alur lengkap: muat acuan -> buat data -> cek keamanan -> split -> simpan ke disk.

    Args:
        reference_file_path: Lokasi file acuan (`labels.json` atau `shelflife_lookup.csv`).
        output_directory_path: Folder tujuan penyimpanan CSV & `generator_config.json`.
        samples_per_scenario: Jumlah baris per skenario (default: 800 -> total 24.000).
        random_seed: Kunci acak terkunci (default: 42).
    """
    output_directory_path.mkdir(parents=True, exist_ok=True)

    # --- 1. Muat Acuan & Bangkitkan Dataset Sintetis ---
    print(f"1. Memuat tabel acuan dari: {reference_file_path.resolve()}")
    lookup_dataframe: pd.DataFrame = load_shelflife_reference_data(reference_file_path)
    total_scenarios: int = len(lookup_dataframe)
    print(f"2. Menghasilkan {samples_per_scenario * total_scenarios:,} baris ({total_scenarios} skenario)...")

    synthetic_dataframe: pd.DataFrame = generate_synthetic_shelf_life_dataset(
        lookup_reference_dataframe=lookup_dataframe,
        samples_per_scenario_count=samples_per_scenario,
        random_seed_integer=random_seed,
    )

    # --- 2. Jalankan 5 Sanity Check Keamanan Pangan ---
    _run_dataset_sanity_checks(synthetic_dataframe)
    print("   Sanity Check lulus: 0 negatif, 0 NaN, lokasi seragam, daging >= 10°C = 0, busuk = 0.")

    # --- 3. Simpan Dataset Utuh & Partisi Train/Val/Test ---
    full_csv_path: Path = output_directory_path / "synthetic_shelflife_dataset.csv"
    synthetic_dataframe.to_csv(full_csv_path, index=False)
    print(f"3. Dataset lengkap disimpan di: {full_csv_path.resolve()}")

    train_dataframe, val_dataframe, test_dataframe = split_synthetic_dataset_by_scenario(
        full_synthetic_dataframe=synthetic_dataframe,
        random_seed_integer=random_seed,
    )
    train_dataframe.to_csv(output_directory_path / "train_shelflife.csv", index=False)
    val_dataframe.to_csv(output_directory_path / "val_shelflife.csv", index=False)
    test_dataframe.to_csv(output_directory_path / "test_shelflife.csv", index=False)
    print(f"4. Split tersimpan -> Train: {len(train_dataframe):,}, Val: {len(val_dataframe):,}, Test: {len(test_dataframe):,}")

    # --- 4. Simpan Metadata Konfigurasi Generator ---
    config_path: Path = output_directory_path / "generator_config.json"
    config_metadata: Dict[str, Any] = build_generator_configuration_metadata(
        synthetic_dataset_dataframe=synthetic_dataframe,
        training_dataframe=train_dataframe,
        validation_dataframe=val_dataframe,
        testing_dataframe=test_dataframe,
        total_scenarios_count=total_scenarios,
        samples_per_scenario=samples_per_scenario,
        random_seed=random_seed,
    )
    config_path.write_text(json.dumps(config_metadata, indent=2), encoding="utf-8")
    print(f"5. Konfigurasi generator disimpan di: {config_path.resolve()}")
    print("\nPROSES GENERASI DATA SINTETIS BERHASIL SELESAI!")


if __name__ == "__main__":
    project_root: Path = Path(__file__).resolve().parent.parent.parent
    execute_full_synthetic_generation_pipeline(
        reference_file_path=project_root / "ml" / "data" / "labels.json",
        output_directory_path=project_root / "ml" / "data",
        samples_per_scenario=800,
        random_seed=42,
    )
