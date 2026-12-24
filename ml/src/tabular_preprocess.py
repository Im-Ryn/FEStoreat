"""Preprocessing & rekayasa fitur tabular untuk model regresi masa simpan (Tahap 2).

Dipisahkan dari `preprocess.py` agar regresi tabular berjalan ringan (murni NumPy & Pandas)
tanpa harus memuat PyTorch. File ini juga menyimpan "rem pengaman" (Zero-Guardrail)
yang memaksa prediksi = 0 hari jika makanan sudah busuk atau berisiko tinggi.
"""

from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin, clone

# --- Konstanta Fisika Pangan (Single Source of Truth untuk Regresi & Generator) ---
IDEAL_STORAGE_TEMPERATURE_CELSIUS: Dict[str, float] = {
    "freezer": -18.0,
    "chiller": 4.0,
    "pantry": 28.0,
    "room": 28.0,
}

# Koefisien Q10: seberapa cepat makanan membusuk tiap suhu naik 10°C (daging lebih sensitif daripada sayur)
Q10_CATEGORY_COEFFICIENTS: Dict[str, float] = {
    "Meat": 2.8,
    "Poultry": 2.8,
    "Fruit": 2.0,
    "Vegetable": 2.0,
    "default": 2.2,
}

# Batas aman pengali suhu agar rumus eksponensial Q10 tidak menghasilkan angka ekstrem tak masuk akal
TEMPERATURE_FACTOR_CLIP_BOUNDS: Dict[str, Tuple[float, float]] = {
    "chiller": (0.25, 1.25),
    "freezer": (0.60, 1.15),
    "pantry": (0.35, 1.30),
}

# --- Konstanta Rem Pengaman Pangan (Food-Safety Zero-Guardrail) ---
ROTTEN_FRESHNESS_THRESHOLD: float = 0.30
HIGH_RISK_ANIMAL_CATEGORIES: Tuple[str, ...] = ("Meat", "Poultry")
ANIMAL_DANGER_ZONE_TEMP_CELSIUS: float = 10.0


def normalize_storage_location(raw_location_text: Any) -> str:
    """Menyeragamkan nama lokasi simpan ('room' diubah menjadi 'pantry', huruf kecil tanpa spasi).

    Args:
        raw_location_text: Teks lokasi penyimpanan mentah.

    Returns:
        Nama lokasi standar ('freezer', 'chiller', atau 'pantry').
    """
    cleaned_location: str = str(raw_location_text).strip().lower()
    return "pantry" if cleaned_location == "room" else cleaned_location


def engineer_shelflife_features(input_dataframe: pd.DataFrame) -> pd.DataFrame:
    """Menambahkan 7 fitur turunan ilmu pangan (biologis + fisika Q10) untuk model regresi.

    Fitur yang ditambahkan:
    1. effective_freshness    : Skor kesegaran yang diskalakan ulang dari [0.30..1.00] ke [0.0..1.0].
    2. expected_base_days     : Estimasi dasar = baseline_duration * (effective_freshness ^ 1.1).
    3. is_rotten_flag         : 1.0 jika makanan busuk (< 0.30), selain itu 0.0.
    4. temp_deviation         : Selisih suhu aktual dengan suhu ideal lokasi simpan (°C).
    5. is_animal_danger_zone  : 1.0 jika Meat/Poultry berada di suhu >= 10°C (zona bahaya bakteri).
    6. q10_temperature_factor : Faktor percepatan/perlambatan pembusukan akibat suhu (Q10).
    7. q10_adjusted_base_days : Estimasi dasar yang sudah dikalikan faktor suhu & rem hewani.

    Args:
        input_dataframe: DataFrame masukan berisi 6 kolom standar (commodity, category,
            storage_location, storage_temp, baseline_duration, freshness_score).

    Returns:
        Salinan DataFrame baru yang sudah ditambah 7 kolom fitur rekayasa.
    """
    # --- 1. Ambil Kolom Numerik sebagai Array NumPy agar Inferensi 1 Baris Tetap < 1 ms ---
    engineered_dataframe: pd.DataFrame = input_dataframe.copy()
    freshness: np.ndarray = engineered_dataframe["freshness_score"].to_numpy(dtype=np.float64)
    baseline_days: np.ndarray = engineered_dataframe["baseline_duration"].to_numpy(dtype=np.float64)
    storage_temp: np.ndarray = engineered_dataframe["storage_temp"].to_numpy(dtype=np.float64)

    locations_series: pd.Series = engineered_dataframe["storage_location"].map(normalize_storage_location)
    categories_series: pd.Series = engineered_dataframe["category"].astype(str).str.strip()

    # --- 2. Hitung 4 Fitur Biologis Dasar ---
    # Makanan di bawah 0.30 dianggap busuk (effective_freshness = 0.0)
    effective_freshness: np.ndarray = np.clip((freshness - ROTTEN_FRESHNESS_THRESHOLD) / 0.70, 0.0, 1.0)
    expected_base_days: np.ndarray = baseline_days * (effective_freshness**1.1)
    is_rotten_flag: np.ndarray = (freshness < ROTTEN_FRESHNESS_THRESHOLD).astype(np.float64)

    ideal_temp: np.ndarray = locations_series.map(
        lambda loc: IDEAL_STORAGE_TEMPERATURE_CELSIUS.get(loc, 28.0)
    ).to_numpy(dtype=np.float64)
    temp_deviation: np.ndarray = storage_temp - ideal_temp

    # --- 3. Deteksi Zona Bahaya Hewani (Daging/Ayam di Suhu >= 10°C) ---
    is_animal_danger_zone: np.ndarray = (
        categories_series.isin(HIGH_RISK_ANIMAL_CATEGORIES).to_numpy(dtype=bool)
        & (storage_temp >= ANIMAL_DANGER_ZONE_TEMP_CELSIUS)
    ).astype(np.float64)

    # --- 4. Hitung Faktor Suhu Eksponensial Q10 & Estimasi Terkoreksi ---
    # Rumus Q10: suhu lebih panas (temp_deviation > 0) -> pangkat negatif -> umur simpan menyusut
    q10_values: np.ndarray = categories_series.map(
        lambda cat: Q10_CATEGORY_COEFFICIENTS.get(cat, Q10_CATEGORY_COEFFICIENTS["default"])
    ).to_numpy(dtype=np.float64)
    raw_q10_factor: np.ndarray = np.power(q10_values, -temp_deviation / 10.0)

    lower_bounds: np.ndarray = locations_series.map(
        lambda loc: TEMPERATURE_FACTOR_CLIP_BOUNDS.get(loc, (0.35, 1.30))[0]
    ).to_numpy(dtype=np.float64)
    upper_bounds: np.ndarray = locations_series.map(
        lambda loc: TEMPERATURE_FACTOR_CLIP_BOUNDS.get(loc, (0.35, 1.30))[1]
    ).to_numpy(dtype=np.float64)

    q10_temperature_factor: np.ndarray = np.clip(raw_q10_factor, lower_bounds, upper_bounds)
    q10_adjusted_base_days: np.ndarray = (
        expected_base_days * q10_temperature_factor * (1.0 - is_animal_danger_zone)
    )

    engineered_dataframe["effective_freshness"] = effective_freshness
    engineered_dataframe["expected_base_days"] = expected_base_days
    engineered_dataframe["is_rotten_flag"] = is_rotten_flag
    engineered_dataframe["temp_deviation"] = temp_deviation
    engineered_dataframe["is_animal_danger_zone"] = is_animal_danger_zone
    engineered_dataframe["q10_temperature_factor"] = q10_temperature_factor
    engineered_dataframe["q10_adjusted_base_days"] = q10_adjusted_base_days
    return engineered_dataframe


def compute_zero_guardrail_mask(input_dataframe: pd.DataFrame) -> np.ndarray:
    """Menandai baris mana saja yang WAJIB dipaksa bernilai 0.0 hari demi keamanan pangan.

    Sebuah baris ditandai True jika memenuhi salah satu dari 3 aturan mutlak:
    1. Sudah busuk (freshness_score < 0.30).
    2. Lokasi simpan dilarang (baseline_duration <= 0.0).
    3. Daging/unggas (Meat/Poultry) berada di suhu zona bahaya (>= 10.0°C).

    Args:
        input_dataframe: DataFrame fitur mentah pangan.

    Returns:
        Array boolean 1D sepanjang jumlah baris input_dataframe.
    """
    freshness: np.ndarray = input_dataframe["freshness_score"].to_numpy(dtype=np.float64)
    baseline_days: np.ndarray = input_dataframe["baseline_duration"].to_numpy(dtype=np.float64)
    storage_temp: np.ndarray = input_dataframe["storage_temp"].to_numpy(dtype=np.float64)
    categories: pd.Series = input_dataframe["category"].astype(str).str.strip()

    is_rotten: np.ndarray = freshness < ROTTEN_FRESHNESS_THRESHOLD
    is_forbidden_location: np.ndarray = baseline_days <= 0.0
    is_animal_danger: np.ndarray = (
        categories.isin(HIGH_RISK_ANIMAL_CATEGORIES).to_numpy(dtype=bool)
        & (storage_temp >= ANIMAL_DANGER_ZONE_TEMP_CELSIUS)
    )
    return is_rotten | is_forbidden_location | is_animal_danger


def apply_food_safety_zero_guardrail(
    raw_features_dataframe: pd.DataFrame,
    predicted_days_array: np.ndarray,
) -> np.ndarray:
    """Memastikan hasil prediksi tidak pernah negatif dan memaksa 0.0 hari pada kasus berbahaya.

    Args:
        raw_features_dataframe: DataFrame fitur mentah pangan sesuai kontrak API.
        predicted_days_array: Angka prediksi mentah sisa hari dari model regresi.

    Returns:
        Array float64 hasil prediksi yang aman (>= 0.0) dan tepat 0.0 pada baris guardrail.
    """
    # Potong angka negatif jadi 0.0, lalu timpa baris berbahaya menjadi tepat 0.0
    guarded_days: np.ndarray = np.maximum(0.0, np.asarray(predicted_days_array, dtype=np.float64)).copy()
    guarded_days[compute_zero_guardrail_mask(raw_features_dataframe)] = 0.0
    return guarded_days


class FoodSafetyGuardrailRegressor(BaseEstimator, RegressorMixin):
    """Pembungkus model Scikit-Learn yang otomatis menerapkan rem keamanan pangan 0 hari saat predict().

    Bisa disimpan dan dimuat dengan `joblib` tanpa bergantung pada PyTorch.
    """

    def __init__(self, estimator: Any = None) -> None:
        """Menyimpan pipeline/model regresi dasar yang akan dibungkus.

        Args:
            estimator: Pipeline Scikit-Learn atau regressor yang menerima DataFrame mentah.
        """
        self.estimator = estimator

    def fit(
        self,
        input_features_dataframe: pd.DataFrame,
        target_days_series: Any = None,
        **fit_parameters: Any,
    ) -> "FoodSafetyGuardrailRegressor":
        """Melatih salinan bersih estimator dasar menggunakan data latih.

        Args:
            input_features_dataframe: DataFrame fitur mentah data latih.
            target_days_series: Target sisa hari simpan (y).
            **fit_parameters: Parameter tambahan opsional untuk estimator dasar.

        Returns:
            Objek FoodSafetyGuardrailRegressor yang sudah terlatih.
        """
        if self.estimator is None:
            raise ValueError("Parameter 'estimator' tidak boleh bernilai None saat fit().")

        # clone() membuat salinan bersih agar aman dipakai di Cross-Validation
        self.fitted_estimator_ = clone(self.estimator)
        self.fitted_estimator_.fit(input_features_dataframe, target_days_series, **fit_parameters)
        return self

    def predict(self, input_features_dataframe: pd.DataFrame) -> np.ndarray:
        """Memprediksi sisa hari simpan lalu melewati rem pengaman 0 hari.

        Args:
            input_features_dataframe: DataFrame fitur mentah pangan sesuai kontrak API.

        Returns:
            Array float64 sisa hari simpan yang aman (>= 0.0).
        """
        active_estimator: Any = getattr(self, "fitted_estimator_", self.estimator)
        if active_estimator is None:
            raise ValueError("Estimator belum diinisialisasi atau dilatih sebelum predict().")

        raw_predictions: np.ndarray = active_estimator.predict(input_features_dataframe)
        return apply_food_safety_zero_guardrail(input_features_dataframe, raw_predictions)


class LocationRoutedShelfLifeRegressor(BaseEstimator, RegressorMixin):
    """Mengarahkan pelatihan & inferensi regresi ke sub-model khusus freezer vs ambient/chilled.

    Memisahkan lokasi `freezer` (-18°C) dari `pantry`/`chiller` agar `quantile_alpha`
    dapat disetel berbeda tanpa menggandakan latensi inferensi 1 sampel di produksi.
    """

    def __init__(
        self,
        ambient_chilled_estimator: Any = None,
        freezer_estimator: Any = None,
    ) -> None:
        """Menyimpan dua pipeline/estimator terpisah untuk rute lokasi penyimpanan.

        Args:
            ambient_chilled_estimator: Pipeline regresi khusus lokasi `pantry` dan `chiller`.
            freezer_estimator: Pipeline regresi khusus lokasi `freezer`.
        """
        self.ambient_chilled_estimator = ambient_chilled_estimator
        self.freezer_estimator = freezer_estimator

    def _compute_freezer_row_mask(self, input_features_dataframe: pd.DataFrame) -> np.ndarray:
        """Menghasilkan mask boolean 1D yang bernilai True untuk baris berlokasi 'freezer'.

        Args:
            input_features_dataframe: DataFrame fitur mentah yang memuat kolom `storage_location`.

        Returns:
            Array boolean 1D sepanjang jumlah baris input_features_dataframe.
        """
        normalized_locations: pd.Series = input_features_dataframe["storage_location"].map(
            normalize_storage_location
        )
        return (normalized_locations == "freezer").to_numpy(dtype=bool)

    def fit(
        self,
        input_features_dataframe: pd.DataFrame,
        target_days_series: Any = None,
        **fit_parameters: Any,
    ) -> "LocationRoutedShelfLifeRegressor":
        """Melatih salinan bersih kedua sub-model hanya pada subset lokasi masing-masing.

        Args:
            input_features_dataframe: DataFrame fitur mentah data latih.
            target_days_series: Target sisa hari masa simpan (y).
            **fit_parameters: Parameter tambahan opsional untuk kedua sub-estimator.

        Returns:
            Objek LocationRoutedShelfLifeRegressor yang sudah terlatih.
        """
        if self.ambient_chilled_estimator is None or self.freezer_estimator is None:
            raise ValueError(
                "Kedua estimator ('ambient_chilled_estimator' dan 'freezer_estimator') "
                "tidak boleh bernilai None saat fit()."
            )

        # --- Pemisahan Baris Berdasarkan Lokasi Simpan ---
        # Mengonversi target ke array NumPy agar aman terhadap indeks non-kontigu dari KFold CV.
        is_freezer_mask: np.ndarray = self._compute_freezer_row_mask(input_features_dataframe)
        target_days_array: np.ndarray = np.asarray(target_days_series, dtype=np.float64)

        # --- Pelatihan Salinan Bersih Sub-Model Ambient/Chilled & Freezer ---
        # clone() memastikan tidak ada kebocoran state antar fold saat 5-Fold Cross-Validation.
        self.ambient_chilled_estimator_ = clone(self.ambient_chilled_estimator)
        self.ambient_chilled_estimator_.fit(
            input_features_dataframe.loc[~is_freezer_mask],
            target_days_array[~is_freezer_mask],
            **fit_parameters,
        )

        self.freezer_estimator_ = clone(self.freezer_estimator)
        self.freezer_estimator_.fit(
            input_features_dataframe.loc[is_freezer_mask],
            target_days_array[is_freezer_mask],
            **fit_parameters,
        )
        return self

    def predict(self, input_features_dataframe: pd.DataFrame) -> np.ndarray:
        """Memprediksi sisa hari simpan dengan hanya mengeksekusi sub-model sesuai lokasi baris.

        Args:
            input_features_dataframe: DataFrame fitur mentah pangan sesuai kontrak API.

        Returns:
            Array float64 berisi prediksi sisa hari simpan untuk setiap baris masukan.
        """
        active_ambient_chilled_estimator: Any = getattr(
            self, "ambient_chilled_estimator_", self.ambient_chilled_estimator
        )
        active_freezer_estimator: Any = getattr(
            self, "freezer_estimator_", self.freezer_estimator
        )
        if active_ambient_chilled_estimator is None or active_freezer_estimator is None:
            raise ValueError(
                "Sub-estimator belum diinisialisasi atau dilatih sebelum predict()."
            )

        # --- Inferensi Terseleksi per Rute Lokasi ---
        # Pada 1 sampel request API, hanya satu sub-model yang dipanggil agar latensi tetap rendah.
        is_freezer_mask: np.ndarray = self._compute_freezer_row_mask(input_features_dataframe)
        predicted_days_array: np.ndarray = np.zeros(
            len(input_features_dataframe), dtype=np.float64
        )

        if np.any(~is_freezer_mask):
            predicted_days_array[~is_freezer_mask] = active_ambient_chilled_estimator.predict(
                input_features_dataframe.loc[~is_freezer_mask]
            )
        if np.any(is_freezer_mask):
            predicted_days_array[is_freezer_mask] = active_freezer_estimator.predict(
                input_features_dataframe.loc[is_freezer_mask]
            )
        return predicted_days_array

