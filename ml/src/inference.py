"""Modul pipeline inferensi dua tahap (Two-Stage Inference Pipeline) untuk estimasi masa simpan pangan.

Pipeline inferensi menghubungkan dua model machine learning:
1. Tahap 1 (Computer Vision): MobileNetV3-Small teroptimasi ONNX Runtime (dengan fallback PyTorch)
   untuk klasifikasi komoditas pangan dan kalkulasi skor kesegaran (Freshness Score) 0.0 - 1.0.
2. Tahap 2 (Shelf-Life Regression): XGBoost Regressor terlatih untuk memprediksi sisa hari masa simpan
   (estimated_days_left) berdasarkan komoditas, kategori, lokasi simpan, suhu, durasi acuan,
   dan skor kesegaran dengan penegakan batasan keamanan pangan (Food Safety Guardrails).

Fitur & Optimasi Latensi Tinggi (< 100 ms):
- Eksekusi ONNX Runtime CPU berkecepatan tinggi (~10 ms) dengan auto-export dari checkpoint PyTorch.
- Fallback mulus ke PyTorch Eager Runtime jika ONNX Runtime belum terpasang.
- Model Warm-Up saat startup untuk mengeliminasi cold-start latency.
- Batch Vectorized Regression untuk memprediksi 3 lokasi simpan sekaligus dalam 1 panggilan XGBoost.
- Threadpool non-blocking pada internal endpoint FastAPI (:8000).
- Kelas TwoStageShelfLifePredictor dengan pola Singleton di memori.
"""

import io
import json
import logging
import os
import sys
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from PIL import Image
from pydantic import BaseModel, Field
from torchvision import models

from ml.src.preprocess import (
    IMAGENET_NORMALIZATION_MEAN,
    IMAGENET_NORMALIZATION_STD,
    TARGET_IMAGE_INPUT_SIZE,
    LetterboxImagePadding,
    engineer_shelflife_features,
    get_image_transform_pipeline,
    load_and_standardize_image,
)

# Mendaftarkan fungsi rekayasa fitur ke modul __main__ untuk kompatibilitas unpickling Pipeline joblib
if "engineer_shelflife_features" not in sys.modules["__main__"].__dict__:
    sys.modules["__main__"].engineer_shelflife_features = engineer_shelflife_features

# --- Konfigurasi Logging Terstruktur ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
module_logger = logging.getLogger("inference_service")

# --- Konstanta Standar & Batasan Sistem ---
DEFAULT_STORAGE_LOCATION: str = "chiller"
VALID_STORAGE_LOCATIONS: List[str] = ["chiller", "freezer", "pantry"]
ROTTEN_SPOILAGE_THRESHOLD: float = 0.30
MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS: int = 3650
DEFAULT_MOBILENET_CHECKPOINT_FILENAME: str = "mobilenetv3_best_collab.pt"
DEFAULT_VISION_CALIBRATION_FILENAME: str = "vision_calibration.json"
MAXIMUM_IMAGE_SIZE_BYTES: int = 5 * 1024 * 1024  # Maksimal 5 Megabytes
ALLOWED_IMAGE_MIME_TYPES: List[str] = [
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/jpg",
]


# --- Skema Respon Data Pydantic v2 (API Contract v1.0.0 & Issue #15) ---
class StorageRecommendationResponse(BaseModel):
    """Skema respon estimasi masa simpan per lokasi penyimpanan pangan."""

    storage_location: str = Field(
        ...,
        description="Lokasi penyimpanan pangan: freezer, chiller, atau pantry",
    )
    estimated_days_left: int = Field(
        ...,
        ge=0,
        le=MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS,
        description="Estimasi sisa hari masa simpan (bilangan bulat 0 hingga 3650 hari)",
    )


class SafeWindowResponse(BaseModel):
    """Skema respon rentang batas hari aman konsumsi pangan."""

    min_days: int = Field(
        ...,
        ge=0,
        le=MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS,
        description="Batas minimum hari aman konsumsi pangan",
    )
    max_days: int = Field(
        ...,
        ge=0,
        le=MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS,
        description="Batas maksimum hari aman konsumsi pangan",
    )


class PredictionResponse(BaseModel):
    """Skema respon inferensi dua tahap estimasi masa simpan bahan pangan."""

    detected_food: str = Field(
        ...,
        description="Nama komoditas bahan pangan yang terdeteksi",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Tingkat keyakinan klasifikasi citra (rentang 0.0 hingga 1.0)",
    )
    freshness_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Skor kesegaran bahan pangan (rentang 0.0 hingga 1.0)",
    )
    ingredient_state: str = Field(
        ...,
        description="Status kondisi bahan pangan: Fresh, SemiFresh, atau Rotten",
    )
    estimated_days_left: int = Field(
        ...,
        ge=0,
        le=MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS,
        description="Estimasi sisa hari masa simpan pada lokasi penyimpanan acuan (chiller)",
    )
    safe_window: SafeWindowResponse = Field(
        ...,
        description="Objek batas rentang hari aman konsumsi pangan (min_days dan max_days)",
    )
    is_spoiled: bool = Field(
        ...,
        description="Status pembusukan pangan (bernilai true jika freshness_score < 0.30)",
    )
    storage_recommendations: List[StorageRecommendationResponse] = Field(
        ...,
        description="Daftar rekomendasi masa simpan pada 3 lokasi (freezer, chiller, pantry)",
    )


_ONNX_LETTERBOX_TRANSFORM: LetterboxImagePadding = LetterboxImagePadding(
    target_spatial_size=TARGET_IMAGE_INPUT_SIZE,
    padding_fill_color=(255, 255, 255),
)
_IMAGENET_MEAN_HWC_FLOAT32: np.ndarray = np.array(
    IMAGENET_NORMALIZATION_MEAN, dtype=np.float32
).reshape(1, 1, 3)
_IMAGENET_INV_STD_HWC_FLOAT32: np.ndarray = (
    1.0 / np.array(IMAGENET_NORMALIZATION_STD, dtype=np.float32)
).reshape(1, 1, 3)


def preprocess_pil_image_to_onnx_numpy(standardized_pil_image: Image.Image) -> np.ndarray:
    """Mengubah PIL.Image RGB menjadi array NumPy NCHW [1, 3, 224, 224] langsung untuk ONNX Runtime.

    Menghindari konversi bolak-balik PIL -> PyTorch Tensor -> NumPy sehingga lebih hemat waktu
    dan alokasi memori, sambil tetap identik secara numerik dengan pipeline Letterbox PyTorch.

    Args:
        standardized_pil_image: Objek PIL.Image RGB yang sudah diluruskan EXIF-nya.

    Returns:
        Array NumPy contiguous float32 berukuran [1, 3, 224, 224] ternormalisasi ImageNet.
    """
    letterboxed_pil_image: Image.Image = _ONNX_LETTERBOX_TRANSFORM(standardized_pil_image)
    normalized_hwc_array: np.ndarray = (
        np.asarray(letterboxed_pil_image, dtype=np.float32) * np.float32(1.0 / 255.0)
        - _IMAGENET_MEAN_HWC_FLOAT32
    ) * _IMAGENET_INV_STD_HWC_FLOAT32
    return np.ascontiguousarray(
        np.transpose(normalized_hwc_array, (2, 0, 1))[np.newaxis, ...],
        dtype=np.float32,
    )


def configure_regressor_cpu_threads(regressor_object: Any, thread_count: int = 1) -> None:
    """Membatasi jumlah thread CPU pada estimator XGBoost di dalam pipeline joblib saat startup.

    Untuk batch kecil (1-3 lokasi simpan per request), menjalankan XGBoost dengan 1 thread
    menghilangkan overhead thread-pool OpenMP dan menjaga latensi stabil saat request konkuren.

    Args:
        regressor_object: Objek pipeline/wrapper Scikit-Learn atau XGBoost hasil joblib.load().
        thread_count: Jumlah thread CPU maksimal untuk inferensi XGBoost (default: 1).
    """
    visited_object_ids: set[int] = set()
    pending_objects: List[Any] = [regressor_object]

    while pending_objects:
        current_object: Any = pending_objects.pop()
        if current_object is None or id(current_object) in visited_object_ids:
            continue
        visited_object_ids.add(id(current_object))

        if hasattr(current_object, "get_booster"):
            try:
                current_object.set_params(n_jobs=thread_count)
                current_object.get_booster().set_param("nthread", thread_count)
            except Exception:
                pass

        for nested_attribute_name in (
            "fitted_estimator_",
            "estimator",
            "ambient_chilled_estimator_",
            "ambient_chilled_estimator",
            "freezer_estimator_",
            "freezer_estimator",
            "regressor_",
            "regressor",
        ):
            nested_child: Any = getattr(current_object, nested_attribute_name, None)
            if nested_child is not None:
                pending_objects.append(nested_child)

        pipeline_steps: Any = getattr(current_object, "steps", None)
        if isinstance(pipeline_steps, list):
            for _, step_estimator in pipeline_steps:
                pending_objects.append(step_estimator)


def safe_convert_tensor_to_numpy(input_tensor: torch.Tensor) -> np.ndarray:
    """Mengonversi PyTorch tensor ke numpy array secara aman lintas versi NumPy 1.x dan 2.x.

    Args:
        input_tensor: Tensor PyTorch yang akan dikonversi.

    Returns:
        Array NumPy berdimensi dan bernilai identik dengan input tensor.
    """
    detached_cpu_tensor = input_tensor.detach().cpu()
    try:
        return detached_cpu_tensor.numpy()
    except RuntimeError:
        return np.array(detached_cpu_tensor.tolist(), dtype=np.float32)


class TwoStageShelfLifePredictor:
    """Kelas pengelola pipeline inferensi 2 tahap dari citra masukan hingga prediksi masa simpan."""

    def __init__(
        self,
        mobilenet_checkpoint_file_path: Optional[Path] = None,
        shelf_life_regressor_file_path: Optional[Path] = None,
        labels_configuration_file_path: Optional[Path] = None,
        hardware_computing_device: Optional[torch.device] = None,
        vision_calibration_file_path: Optional[Path] = None,
    ) -> None:
        """Menginisialisasi pipeline inferensi dan memuat model ke memori komputasi.

        Args:
            mobilenet_checkpoint_file_path: Path berkas checkpoint PyTorch (.pt).
            shelf_life_regressor_file_path: Path berkas model regresi joblib (.joblib).
            labels_configuration_file_path: Path berkas konfigurasi label JSON (labels.json).
            hardware_computing_device: Perangkat komputasi PyTorch (CUDA, MPS, atau CPU).
        """
        # --- 1. Penentuan Path Berkas Proyek ---
        project_root_directory: Path = Path(__file__).resolve().parent.parent.parent

        self.mobilenet_checkpoint_path: Path = (
            mobilenet_checkpoint_file_path
            or project_root_directory / "ml" / "models" / "checkpoints" / DEFAULT_MOBILENET_CHECKPOINT_FILENAME
        )
        self.onnx_model_path: Path = (
            project_root_directory
            / "ml"
            / "models"
            / "artifacts"
            / f"{self.mobilenet_checkpoint_path.stem}.onnx"
        )
        self.shelf_life_regressor_path: Path = (
            shelf_life_regressor_file_path
            or project_root_directory / "ml" / "models" / "artifacts" / "shelflife_regressor.joblib"
        )
        self.labels_configuration_path: Path = (
            labels_configuration_file_path
            or project_root_directory / "ml" / "data" / "labels.json"
        )
        self.vision_calibration_path: Path = (
            vision_calibration_file_path
            or project_root_directory / "ml" / "models" / "artifacts" / DEFAULT_VISION_CALIBRATION_FILENAME
        )

        # --- 2. Pemilihan Perangkat Komputasi & Optimasi Thread CPU ---
        if hardware_computing_device is not None:
            self.hardware_computing_device: torch.device = hardware_computing_device
        else:
            self.hardware_computing_device = torch.device(
                "cuda" if torch.cuda.is_available() else "cpu"
            )

        if self.hardware_computing_device.type == "cpu":
            optimal_cpu_threads_count: int = max(1, min(4, os.cpu_count() or 1))
            torch.set_num_threads(optimal_cpu_threads_count)

        # Inisialisasi atribut penyimpan model
        self.onnx_inference_session: Optional[Any] = None
        self.onnx_input_binding_name: Optional[str] = None
        self.mobilenet_model_instance: Optional[nn.Module] = None
        self.shelf_life_regressor_pipeline: Optional[Any] = None
        self.labels_configuration_dictionary: Dict[str, Any] = {}

        # Cache struktur data vektor untuk kalkulasi Stage 1 berkecepatan tinggi
        self.ordered_commodity_names_list: List[str] = []
        self.fresh_class_indices_tensor: Optional[torch.Tensor] = None
        self.rotten_class_indices_tensor: Optional[torch.Tensor] = None
        self.fresh_class_indices_numpy: Optional[np.ndarray] = None
        self.rotten_class_indices_numpy: Optional[np.ndarray] = None

        # Parameter kalibrasi temperatur (default netral 1.0 / 0.0 jika belum dikalibrasi)
        self.logit_temperature: float = 1.0
        self.freshness_temperature: float = 1.0
        self.freshness_logit_bias: float = 0.0

        # Cache pipeline transformasi inferensi (hindari instansiasi berulang per request)
        self.inference_transform_pipeline = get_image_transform_pipeline("inference")

        # --- 3. Pemuatan Seluruh Artefak ke Memori Sekaligus ---
        self._load_labels_configuration()
        self._load_vision_calibration_parameters()
        self._load_vision_classifier_model()
        self._load_shelf_life_regressor_model()

        # --- 4. Warm-Up Inferensi (Eliminasi Cold-Start Latency) ---
        self._warmup_models()

    def _load_labels_configuration(self) -> None:
        """Membaca berkas konfigurasi labels.json dan membangun indeks tensor & numpy tervektorisasi."""
        if not self.labels_configuration_path.exists():
            raise FileNotFoundError(
                f"Berkas konfigurasi label tidak ditemukan pada: {self.labels_configuration_path}"
            )

        with open(self.labels_configuration_path, mode="r", encoding="utf-8") as labels_file_reader:
            self.labels_configuration_dictionary = json.load(labels_file_reader)

        # --- Pra-Kalkulasi Indeks Kelas untuk Eliminasi Loop Python ---
        commodity_metadata_dict = self.labels_configuration_dictionary.get("commodity_metadata", {})
        self.ordered_commodity_names_list = sorted(commodity_metadata_dict.keys())

        fresh_indices_list: List[int] = []
        rotten_indices_list: List[int] = []

        for commodity_name_item in self.ordered_commodity_names_list:
            commodity_item_metadata = commodity_metadata_dict[commodity_name_item]
            fresh_indices_list.append(int(commodity_item_metadata["fresh_class_idx"]))
            rotten_indices_list.append(int(commodity_item_metadata["rotten_class_idx"]))

        self.fresh_class_indices_numpy = np.array(fresh_indices_list, dtype=np.int64)
        self.rotten_class_indices_numpy = np.array(rotten_indices_list, dtype=np.int64)

        self.fresh_class_indices_tensor = torch.tensor(
            fresh_indices_list,
            dtype=torch.long,
            device=self.hardware_computing_device,
        )
        self.rotten_class_indices_tensor = torch.tensor(
            rotten_indices_list,
            dtype=torch.long,
            device=self.hardware_computing_device,
        )

        module_logger.info("Konfigurasi label berhasil dimuat dari %s", self.labels_configuration_path.name)

    def _apply_calibration_dict(self, calibration_payload: Dict[str, Any]) -> None:
        """Memvalidasi dan menerapkan parameter kalibrasi temperatur dari JSON atau checkpoint."""
        self.logit_temperature = float(
            np.clip(float(calibration_payload.get("logit_temperature", 1.0)), 0.10, 10.0)
        )
        self.freshness_temperature = float(
            np.clip(float(calibration_payload.get("freshness_temperature", 1.0)), 0.10, 10.0)
        )
        self.freshness_logit_bias = float(
            np.clip(float(calibration_payload.get("freshness_logit_bias", 0.0)), -10.0, 10.0)
        )

    def _load_vision_calibration_parameters(self) -> None:
        """Memuat parameter kalibrasi temperatur opsional dari vision_calibration.json."""
        if not self.vision_calibration_path.exists():
            return
        try:
            calibration_payload = json.loads(self.vision_calibration_path.read_text(encoding="utf-8"))
            if isinstance(calibration_payload, dict):
                self._apply_calibration_dict(calibration_payload)
                module_logger.info(
                    "Kalibrasi Vision aktif (T_logit=%.3f, T_fresh=%.3f, b_fresh=%+.3f)",
                    self.logit_temperature,
                    self.freshness_temperature,
                    self.freshness_logit_bias,
                )
        except Exception as cal_err:
            module_logger.warning("Gagal membaca %s (%s), memakai temperatur default 1.0.", self.vision_calibration_path.name, str(cal_err))

    def _load_vision_classifier_model(self) -> None:
        """Memuat model Stage 1: Mengutamakan ONNX Runtime (tercepat), dengan fallback PyTorch Eager."""
        # --- 1. Coba Otomatis Ekspor ke ONNX (Fallback ke /tmp jika Volume Docker Read-Only) ---
        if not self.onnx_model_path.exists() and self.mobilenet_checkpoint_path.exists():
            fallback_temp_onnx_path: Path = (
                Path(tempfile.gettempdir()) / f"{self.mobilenet_checkpoint_path.stem}.onnx"
            )
            if fallback_temp_onnx_path.exists():
                self.onnx_model_path = fallback_temp_onnx_path
            else:
                from ml.src.export_onnx import export_mobilenet_to_onnx

                for candidate_onnx_path in (self.onnx_model_path, fallback_temp_onnx_path):
                    try:
                        export_mobilenet_to_onnx(
                            checkpoint_file_path=self.mobilenet_checkpoint_path,
                            output_onnx_file_path=candidate_onnx_path,
                            opset_version=14,
                            enable_dynamic_batching=True,
                        )
                        self.onnx_model_path = candidate_onnx_path
                        break
                    except (PermissionError, OSError) as readonly_export_error:
                        module_logger.warning(
                            "Ekspor ONNX ke %s gagal (%s), mencoba lokasi cadangan.",
                            candidate_onnx_path,
                            str(readonly_export_error),
                        )
                    except Exception as onnx_export_error:
                        module_logger.warning("Ekspor otomatis ke format ONNX dilewati: %s", str(onnx_export_error))
                        break

        # --- 2. Coba Pemuatan Menggunakan ONNX Runtime (Inference Engine Tercepat di CPU) ---
        if self.onnx_model_path.exists():
            try:
                import onnxruntime as ort

                session_options = ort.SessionOptions()
                session_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                session_options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                session_options.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
                session_options.inter_op_num_threads = 1

                self.onnx_inference_session = ort.InferenceSession(
                    str(self.onnx_model_path),
                    sess_options=session_options,
                    providers=["CPUExecutionProvider"],
                )
                self.onnx_input_binding_name = self.onnx_inference_session.get_inputs()[0].name
                module_logger.info(
                    "Model Computer Vision berhasil dimuat menggunakan ONNX Runtime CPU: %s",
                    self.onnx_model_path.name,
                )
                return
            except Exception as onnx_load_error:
                module_logger.warning(
                    "Gagal memuat sesi ONNX Runtime (%s). Berpindah ke fallback PyTorch.",
                    str(onnx_load_error),
                )
                self.onnx_inference_session = None

        # --- 3. Fallback: Pemuatan Model PyTorch Eager ---
        self._load_mobilenet_pytorch_fallback()

    def _load_mobilenet_pytorch_fallback(self) -> None:
        """Menginstansiasi arsitektur MobileNetV3-Small tunggal dan memuat bobot dari checkpoint PyTorch."""
        # --- Validasi Keberadaan Checkpoint Terlatih (Fail-Fast Tanpa Fallback Bobot Acak) ---
        # Mencegah layanan berjalan diam-diam menggunakan bobot acak apabila berkas .onnx dan .pt tidak tersedia.
        if not self.mobilenet_checkpoint_path.exists():
            missing_model_error_message: str = (
                f"Berkas model Computer Vision tidak ditemukan baik pada format ONNX ({self.onnx_model_path}) "
                f"maupun checkpoint PyTorch ({self.mobilenet_checkpoint_path}). "
                "Layanan inferensi dihentikan agar tidak menghasilkan prediksi acak tanpa bobot terlatih."
            )
            module_logger.error(missing_model_error_message)
            raise FileNotFoundError(missing_model_error_message)

        checkpoint_payload = torch.load(
            self.mobilenet_checkpoint_path,
            map_location=self.hardware_computing_device,
        )

        number_of_target_classes: int = (
            checkpoint_payload.get("hyperparameters", {}).get("number_of_target_classes", 20)
            if isinstance(checkpoint_payload, dict)
            else 20
        )
        arch_hint: str = (
            str(
                checkpoint_payload.get("hyperparameters", {}).get(
                    "backbone_name",
                    checkpoint_payload.get("model_architecture", "mobilenet_v3_small"),
                )
            )
            if isinstance(checkpoint_payload, dict)
            else "mobilenet_v3_small"
        )
        if isinstance(checkpoint_payload, dict) and "calibration" in checkpoint_payload and not self.vision_calibration_path.exists():
            if isinstance(checkpoint_payload["calibration"], dict):
                self._apply_calibration_dict(checkpoint_payload["calibration"])

        if "large" in arch_hint.lower():
            mobilenet_network_architecture = models.mobilenet_v3_large(weights=None)
        else:
            mobilenet_network_architecture = models.mobilenet_v3_small(weights=None)
        classifier_input_dimension = mobilenet_network_architecture.classifier[3].in_features
        mobilenet_network_architecture.classifier[3] = nn.Linear(
            classifier_input_dimension, number_of_target_classes
        )

        if isinstance(checkpoint_payload, dict) and "model_state_dict" in checkpoint_payload:
            model_weights_state_dict = checkpoint_payload["model_state_dict"]
        else:
            model_weights_state_dict = checkpoint_payload

        mobilenet_network_architecture.load_state_dict(model_weights_state_dict)
        mobilenet_network_architecture.to(self.hardware_computing_device)
        mobilenet_network_architecture.eval()
        self.mobilenet_model_instance = mobilenet_network_architecture

        module_logger.info(
            "Model MobileNetV3-Small (PyTorch Fallback) berhasil dimuat pada perangkat: %s",
            self.hardware_computing_device.type.upper(),
        )

    def _load_shelf_life_regressor_model(self) -> None:
        """Memuat artefak model regresi masa simpan terlatih (.joblib) secara fail-fast."""
        # --- Validasi Keberadaan Artefak Regresi Terlatih (Tanpa Fallback Formula Cadangan) ---
        # Mencegah layanan mengembalikan prediksi dari formula biologis sederhana apabila berkas .joblib belum terpasang.
        if not self.shelf_life_regressor_path.exists():
            missing_regressor_error_message: str = (
                f"Berkas model regresi masa simpan (.joblib) tidak ditemukan pada {self.shelf_life_regressor_path}. "
                "Layanan inferensi dihentikan agar tidak jatuh ke formula cadangan tanpa model terlatih."
            )
            module_logger.error(missing_regressor_error_message)
            raise FileNotFoundError(missing_regressor_error_message)

        try:
            import joblib

            self.shelf_life_regressor_pipeline = joblib.load(self.shelf_life_regressor_path)
            configure_regressor_cpu_threads(self.shelf_life_regressor_pipeline, thread_count=1)
            module_logger.info(
                "Model regresi XGBoost berhasil dimuat dari %s (nthread=1)",
                self.shelf_life_regressor_path.name,
            )
        except Exception as load_error:
            regressor_load_error_message: str = (
                f"Gagal memuat artefak model regresi joblib pada {self.shelf_life_regressor_path}: {load_error}"
            )
            module_logger.error(regressor_load_error_message)
            self.shelf_life_regressor_pipeline = None
            raise RuntimeError(regressor_load_error_message) from load_error

    def _warmup_models(self) -> None:
        """Melakukan warm-up inferensi (dummy forward pass) untuk mengeliminasi cold-start latency."""
        try:
            dummy_image_tensor = torch.zeros(
                1, 3, 224, 224,
                dtype=torch.float32,
                device=self.hardware_computing_device,
            )

            # Warm-up ONNX Runtime atau PyTorch
            if self.onnx_inference_session is not None and self.onnx_input_binding_name is not None:
                dummy_numpy_array = np.zeros((1, 3, 224, 224), dtype=np.float32)
                _ = self.onnx_inference_session.run(None, {self.onnx_input_binding_name: dummy_numpy_array})
            elif self.mobilenet_model_instance is not None:
                with torch.inference_mode():
                    _ = self.mobilenet_model_instance(dummy_image_tensor)

            # Warm-up XGBoost Regressor
            if self.shelf_life_regressor_pipeline is not None:
                dummy_feature_dataframe = pd.DataFrame([
                    {
                        "commodity": "Tomato",
                        "category": "Vegetable",
                        "storage_location": "chiller",
                        "storage_temp": 4.0,
                        "baseline_duration": 7.0,
                        "freshness_score": 0.85,
                    }
                ])
                _ = self.shelf_life_regressor_pipeline.predict(dummy_feature_dataframe)

            module_logger.info("Warm-up inferensi model berhasil dilakukan. Layanan siap beroperasi < 100 ms.")
        except Exception as warmup_error:
            module_logger.warning("Pemanasan model (warm-up) dilewati: %s", str(warmup_error))

    def execute_stage_one_computer_vision(
        self,
        raw_image_input: Union[bytes, Path, str, Image.Image],
    ) -> Dict[str, Any]:
        """Mengeksekusi Tahap 1: Memproses citra dengan ONNX Runtime (atau PyTorch) untuk mendeteksi bahan pangan dan kesegaran.

        Args:
            raw_image_input: Byte mentah citra masukan, path file, atau objek PIL.Image.

        Returns:
            Dictionary berisi detected_food, confidence, freshness_score, dan status kondisi biner.
        """
        # --- 1. Standardisasi Citra Masukan ---
        standardized_pil_image: Image.Image = load_and_standardize_image(raw_image_input)

        # --- 2. Transformasi Spasial & Normalisasi ImageNet Menggunakan Pipeline Ter-cache ---
        preprocessed_tensor: torch.Tensor = self.inference_transform_pipeline(standardized_pil_image)
        batched_image_tensor: torch.Tensor = preprocessed_tensor.unsqueeze(0)

        # --- 3. Eksekusi Model (ONNX Runtime Super Cepat atau PyTorch Fallback) ---
        logit_temp: float = max(0.10, float(getattr(self, "logit_temperature", 1.0)))
        freshness_temp: float = max(0.10, float(getattr(self, "freshness_temperature", 1.0)))
        freshness_bias: float = float(getattr(self, "freshness_logit_bias", 0.0))

        if self.onnx_inference_session is not None and self.onnx_input_binding_name is not None:
            # Menggunakan jalur NumPy langsung (tanpa roundtrip torch.Tensor) untuk ONNX Runtime CPU
            batched_image_numpy: np.ndarray = preprocess_pil_image_to_onnx_numpy(standardized_pil_image)
            onnx_runtime_outputs_list = self.onnx_inference_session.run(
                None, {self.onnx_input_binding_name: batched_image_numpy}
            )
            raw_output_logits_array: np.ndarray = onnx_runtime_outputs_list[0]
            raw_logits_1d: np.ndarray = raw_output_logits_array.squeeze(0).astype(np.float64)

            # Softmax numerik stabil dengan dukungan Temperature Scaling (T_logit)
            scaled_logits_array = raw_output_logits_array / logit_temp
            shifted_logits_array = scaled_logits_array - np.max(scaled_logits_array, axis=-1, keepdims=True)
            exponential_logits_array = np.exp(shifted_logits_array)
            softmax_probabilities_array: np.ndarray = (
                exponential_logits_array / np.sum(exponential_logits_array, axis=-1, keepdims=True)
            ).squeeze(0)

            fresh_probabilities_array = softmax_probabilities_array[self.fresh_class_indices_numpy]
            rotten_probabilities_array = softmax_probabilities_array[self.rotten_class_indices_numpy]

            aggregated_commodity_probabilities = fresh_probabilities_array + rotten_probabilities_array
            predicted_commodity_index_int: int = int(np.argmax(aggregated_commodity_probabilities))

            detected_commodity_name: str = self.ordered_commodity_names_list[predicted_commodity_index_int]
            commodity_confidence_score: float = float(
                aggregated_commodity_probabilities[predicted_commodity_index_int]
            )

            chosen_fresh_probability: float = float(fresh_probabilities_array[predicted_commodity_index_int])
            chosen_rotten_probability: float = float(rotten_probabilities_array[predicted_commodity_index_int])
            chosen_fresh_logit: float = float(raw_logits_1d[self.fresh_class_indices_numpy[predicted_commodity_index_int]])
            chosen_rotten_logit: float = float(raw_logits_1d[self.rotten_class_indices_numpy[predicted_commodity_index_int]])

        elif self.mobilenet_model_instance is not None:
            # Fallback PyTorch Eager Runtime menggunakan pipeline transformasi PyTorch ter-cache
            preprocessed_tensor: torch.Tensor = self.inference_transform_pipeline(standardized_pil_image)
            batched_image_tensor: torch.Tensor = preprocessed_tensor.unsqueeze(0)
            batched_device_tensor = batched_image_tensor.to(self.hardware_computing_device, non_blocking=True)
            self.mobilenet_model_instance.eval()
            with torch.inference_mode():
                output_logits_tensor: torch.Tensor = self.mobilenet_model_instance(batched_device_tensor)
                raw_logits_single: torch.Tensor = output_logits_tensor.squeeze(0)
                softmax_probabilities_tensor: torch.Tensor = torch.softmax(
                    output_logits_tensor / logit_temp, dim=1
                ).squeeze(0)

                fresh_probabilities_tensor = softmax_probabilities_tensor[self.fresh_class_indices_tensor]
                rotten_probabilities_tensor = softmax_probabilities_tensor[self.rotten_class_indices_tensor]

                aggregated_commodity_probabilities_tensor = (
                    fresh_probabilities_tensor + rotten_probabilities_tensor
                )
                predicted_commodity_index_int = int(
                    torch.argmax(aggregated_commodity_probabilities_tensor).item()
                )

                detected_commodity_name = self.ordered_commodity_names_list[predicted_commodity_index_int]
                commodity_confidence_score = float(
                    aggregated_commodity_probabilities_tensor[predicted_commodity_index_int].item()
                )

                chosen_fresh_probability = float(
                    fresh_probabilities_tensor[predicted_commodity_index_int].item()
                )
                chosen_rotten_probability = float(
                    rotten_probabilities_tensor[predicted_commodity_index_int].item()
                )
                chosen_fresh_logit = float(
                    raw_logits_single[self.fresh_class_indices_tensor[predicted_commodity_index_int]].item()
                )
                chosen_rotten_logit = float(
                    raw_logits_single[self.rotten_class_indices_tensor[predicted_commodity_index_int]].item()
                )
        else:
            raise RuntimeError("Tidak ada model Computer Vision aktif (baik ONNX maupun PyTorch).")

        # --- 4. Kalkulasi Skor Kesegaran Ternormalisasi Lokal (Dengan Dukungan Kalibrasi T_fresh & b_fresh) ---
        use_custom_freshness_calibration: bool = (
            abs(freshness_temp - 1.0) > 1e-6 or abs(freshness_bias) > 1e-6
        )
        if use_custom_freshness_calibration:
            calibrated_delta_logit: float = (
                (chosen_fresh_logit - chosen_rotten_logit) + freshness_bias
            ) / freshness_temp
            calculated_freshness_score = float(
                1.0 / (1.0 + np.exp(-np.clip(calibrated_delta_logit, -30.0, 30.0)))
            )
        else:
            combined_probability_denominator: float = chosen_fresh_probability + chosen_rotten_probability
            if combined_probability_denominator > 1e-7:
                calculated_freshness_score = chosen_fresh_probability / combined_probability_denominator
            else:
                calculated_freshness_score = 0.50

        # --- 5. Penentuan Kategori Kondisi Kesegaran (Seragam dengan Threshold Busuk < 0.30) ---
        if calculated_freshness_score >= 0.70:
            detected_condition_label: str = "Fresh"
        elif calculated_freshness_score >= ROTTEN_SPOILAGE_THRESHOLD:
            detected_condition_label = "SemiFresh"
        else:
            detected_condition_label = "Rotten"

        # Kembalikan skor mentah tanpa pembulatan prematur agar batas < 0.30 (mis. 0.296) tidak tergeser naik ke 0.30.
        return {
            "detected_food": detected_commodity_name,
            "confidence": float(commodity_confidence_score),
            "freshness_score": float(calculated_freshness_score),
            "detected_condition": detected_condition_label,
            "standardized_pil_image": standardized_pil_image,
        }

    def execute_stage_two_batch_shelf_life_estimation(
        self,
        detected_food: str,
        freshness_score: float,
        storage_locations: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Mengeksekusi Tahap 2 secara batch untuk semua lokasi simpan dalam 1 operasi tervektorisasi.

        Args:
            detected_food: Nama komoditas makanan hasil Tahap 1.
            freshness_score: Skor kesegaran hasil Tahap 1 (0.0 - 1.0).
            storage_locations: Daftar lokasi penyimpanan target (default: freezer, chiller, pantry).

        Returns:
            List of dict sesuai format API: [{"storage_location": str, "estimated_days_left": int}, ...]
        """
        target_locations: List[str] = storage_locations or ["freezer", "chiller", "pantry"]

        # Guardrail Cepat: Makanan Busuk Langsung 0 Hari (< 0.01 ms)
        if freshness_score < ROTTEN_SPOILAGE_THRESHOLD:
            return [
                {"storage_location": location_name, "estimated_days_left": 0}
                for location_name in target_locations
            ]

        commodity_metadata_dict = self.labels_configuration_dictionary.get("commodity_metadata", {})
        target_commodity_info = commodity_metadata_dict.get(detected_food, {})
        commodity_category: str = str(target_commodity_info.get("category", "General"))
        storage_rules_dict = target_commodity_info.get("storage_rules", {})

        storage_recommendations_result: List[Dict[str, Any]] = []
        locations_requiring_regression: List[str] = []
        batch_regression_rows: List[Dict[str, Any]] = []

        for location_name in target_locations:
            normalized_location_name = location_name.strip().lower()
            location_rule_entry = storage_rules_dict.get(normalized_location_name, {})

            storage_temperature_celsius: float = float(location_rule_entry.get("storage_temp", 4.0))
            baseline_duration_days: float = float(location_rule_entry.get("baseline_mid_days", 0.0))

            # Aturan Keamanan Pangan: Jika baseline <= 0.0 (misal Beef/Chicken pantry atau Cucumber freezer), return 0 hari
            if baseline_duration_days <= 0.0:
                storage_recommendations_result.append(
                    {"storage_location": normalized_location_name, "estimated_days_left": 0}
                )
            elif self.shelf_life_regressor_pipeline is not None:
                locations_requiring_regression.append(normalized_location_name)
                batch_regression_rows.append(
                    {
                        "commodity": detected_food,
                        "category": commodity_category,
                        "storage_location": normalized_location_name,
                        "storage_temp": storage_temperature_celsius,
                        "baseline_duration": baseline_duration_days,
                        "freshness_score": freshness_score,
                    }
                )
            else:
                raise RuntimeError(
                    "Model regresi masa simpan (.joblib) belum dimuat ke memori. "
                    "Pastikan berkas shelflife_regressor.joblib tersedia di ml/models/artifacts/."
                )

        # --- Prediksi Batch & Pembulatan Terdekat Sesudah Zero-Guardrail ---
        # Zero-guardrail (freshness < 0.30, baseline <= 0, Meat/Poultry >= 10°C) sudah dieksekusi di dalam
        # FoodSafetyGuardrailRegressor.predict(), lalu dibulatkan terdekat (0..3650) tanpa memaksa max(1, ...).
        if batch_regression_rows and self.shelf_life_regressor_pipeline is not None:
            batch_feature_dataframe = pd.DataFrame(batch_regression_rows)
            predicted_days_array = self.shelf_life_regressor_pipeline.predict(batch_feature_dataframe)

            for index, location_name in enumerate(locations_requiring_regression):
                predicted_days_value: int = min(
                    MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS,
                    max(0, int(round(float(predicted_days_array[index])))),
                )
                storage_recommendations_result.append(
                    {"storage_location": location_name, "estimated_days_left": predicted_days_value}
                )

        location_order_lookup = {loc: idx for idx, loc in enumerate(target_locations)}
        storage_recommendations_result.sort(key=lambda item: location_order_lookup.get(item["storage_location"], 99))

        return storage_recommendations_result

    def execute_stage_two_shelf_life_estimation(
        self,
        detected_food: str,
        freshness_score: float,
        storage_location: str = DEFAULT_STORAGE_LOCATION,
    ) -> Tuple[int, Dict[str, Any]]:
        """Mengeksekusi Tahap 2 untuk satu lokasi penyimpanan tunggal (Backward Compatibility)."""
        stage_two_single_start_timestamp: float = time.perf_counter()
        normalized_storage_location: str = storage_location.strip().lower()
        if normalized_storage_location not in VALID_STORAGE_LOCATIONS:
            normalized_storage_location = DEFAULT_STORAGE_LOCATION

        batch_result = self.execute_stage_two_batch_shelf_life_estimation(
            detected_food=detected_food,
            freshness_score=freshness_score,
            storage_locations=[normalized_storage_location],
        )
        estimated_days = batch_result[0]["estimated_days_left"]

        elapsed_ms = (time.perf_counter() - stage_two_single_start_timestamp) * 1000.0
        metadata: Dict[str, Any] = {
            "commodity": detected_food,
            "storage_location": normalized_storage_location,
            "freshness_score": freshness_score,
            "latency_ms": round(elapsed_ms, 4),
        }
        return estimated_days, metadata

    def predict_shelf_life_from_image_bytes(
        self,
        raw_image_input: Union[bytes, Path, str, Image.Image],
    ) -> Dict[str, Any]:
        """Mengeksekusi alur inferensi lengkap (Tahap 1 + Tahap 2) dengan pengukuran latensi terpisah per tahap.

        Args:
            raw_image_input: Citra berupa byte mentah (dari API request), path berkas, atau objek PIL.

        Returns:
            Dictionary hasil prediksi akhir sesuai API Contract v1.0.0.
        """
        pipeline_start_timestamp: float = time.perf_counter()

        # --- Eksekusi Tahap 1: Computer Vision (ONNX Runtime / MobileNetV3) ---
        stage_one_start_timestamp: float = time.perf_counter()
        stage_one_result_dict: Dict[str, Any] = self.execute_stage_one_computer_vision(
            raw_image_input=raw_image_input
        )
        stage_one_end_timestamp: float = time.perf_counter()
        vision_latency_milliseconds: float = (
            stage_one_end_timestamp - stage_one_start_timestamp
        ) * 1000.0

        detected_food_name: str = stage_one_result_dict["detected_food"]
        commodity_confidence_value: float = stage_one_result_dict["confidence"]
        freshness_score_value: float = stage_one_result_dict["freshness_score"]

        # --- Eksekusi Tahap 2: Regresi Masa Simpan Batch 3 Lokasi Simpan Sekaligus ---
        stage_two_start_timestamp: float = time.perf_counter()
        storage_recommendations_list: List[Dict[str, Any]] = (
            self.execute_stage_two_batch_shelf_life_estimation(
                detected_food=detected_food_name,
                freshness_score=freshness_score_value,
                storage_locations=["freezer", "chiller", "pantry"],
            )
        )
        stage_two_end_timestamp: float = time.perf_counter()
        regression_latency_milliseconds: float = (
            stage_two_end_timestamp - stage_two_start_timestamp
        ) * 1000.0

        # --- Kalkulasi Parameter Kontrak Respon API (Issue #15 & API Contract v1.0.0) ---
        is_food_spoiled: bool = bool(freshness_score_value < ROTTEN_SPOILAGE_THRESHOLD)

        if freshness_score_value >= 0.70:
            calculated_ingredient_state: str = "Fresh"
        elif freshness_score_value >= ROTTEN_SPOILAGE_THRESHOLD:
            calculated_ingredient_state: str = "SemiFresh"
        else:
            calculated_ingredient_state: str = "Rotten"

        # Mengambil estimasi hari tersisa untuk lokasi acuan utama (chiller)
        primary_chiller_days_left: int = 0
        for recommendation_item in storage_recommendations_list:
            if recommendation_item.get("storage_location") == "chiller":
                primary_chiller_days_left = int(recommendation_item.get("estimated_days_left", 0))
                break

        # Menghitung batas rentang aman konsumsi pangan (safe_window)
        if is_food_spoiled:
            primary_chiller_days_left = 0
            safe_window_minimum_days: int = 0
            safe_window_maximum_days: int = 0
        else:
            commodity_rules_dictionary = (
                self.labels_configuration_dictionary.get("commodity_metadata", {})
                .get(detected_food_name, {})
                .get("storage_rules", {})
                .get("chiller", {})
            )
            baseline_minimum_duration: float = float(
                commodity_rules_dictionary.get("baseline_min_days", 1.0)
            )
            baseline_maximum_duration: float = float(
                commodity_rules_dictionary.get("baseline_max_days", baseline_minimum_duration)
            )
            freshness_decay_multiplier: float = float(freshness_score_value**1.2)
            safe_window_minimum_days = min(
                MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS,
                max(0, int(round(baseline_minimum_duration * freshness_decay_multiplier))),
            )
            safe_window_maximum_days = min(
                MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS,
                max(
                    safe_window_minimum_days,
                    int(round(baseline_maximum_duration * freshness_decay_multiplier)),
                ),
            )

        pipeline_end_timestamp: float = time.perf_counter()
        total_latency_milliseconds: float = (
            pipeline_end_timestamp - pipeline_start_timestamp
        ) * 1000.0

        engine_name: str = (
            "ONNX Runtime CPU"
            if self.onnx_inference_session is not None
            else "PyTorch Eager"
        )
        module_logger.info(
            "Inferensi Selesai [%s]: %s (Conf: %.2f, Freshness: %.2f) | "
            "Vision: %.2f ms | Regresi Batch: %.2f ms | Total: %.2f ms",
            engine_name,
            detected_food_name,
            commodity_confidence_value,
            freshness_score_value,
            vision_latency_milliseconds,
            regression_latency_milliseconds,
            total_latency_milliseconds,
        )

        # Memastikan skor busuk di [0.29995, 0.30) tidak terserialisasi naik menjadi 0.30
        # sehingga konsisten dengan is_spoiled=True pada validasi Ktor & Android.
        serialized_freshness_score: float = round(float(freshness_score_value), 4)
        if is_food_spoiled and serialized_freshness_score >= ROTTEN_SPOILAGE_THRESHOLD:
            serialized_freshness_score = 0.2999

        final_prediction_response: Dict[str, Any] = {
            "detected_food": detected_food_name,
            "confidence": round(float(commodity_confidence_value), 4),
            "freshness_score": serialized_freshness_score,
            "ingredient_state": calculated_ingredient_state,
            "estimated_days_left": primary_chiller_days_left,
            "safe_window": {
                "min_days": safe_window_minimum_days,
                "max_days": safe_window_maximum_days,
            },
            "is_spoiled": is_food_spoiled,
            "storage_recommendations": storage_recommendations_list,
        }

        return final_prediction_response


# --- Pola Singleton Thread-Safe untuk Instance Predictor Global ---
_GLOBAL_PREDICTOR_INSTANCE: Optional[TwoStageShelfLifePredictor] = None
_GLOBAL_PREDICTOR_LOCK: threading.Lock = threading.Lock()


def get_global_two_stage_predictor() -> TwoStageShelfLifePredictor:
    """Mengembalikan satu instance TwoStageShelfLifePredictor global secara thread-safe.

    Returns:
        Objek TwoStageShelfLifePredictor siap pakai.
    """
    global _GLOBAL_PREDICTOR_INSTANCE
    if _GLOBAL_PREDICTOR_INSTANCE is None:
        with _GLOBAL_PREDICTOR_LOCK:
            if _GLOBAL_PREDICTOR_INSTANCE is None:
                _GLOBAL_PREDICTOR_INSTANCE = TwoStageShelfLifePredictor()
    return _GLOBAL_PREDICTOR_INSTANCE


# --- Integrasi Aplikasi Web Internal FastAPI ---
try:
    from fastapi import FastAPI, File, HTTPException, UploadFile, status

    @asynccontextmanager
    async def fastapi_application_lifespan(fastapi_application: FastAPI) -> AsyncIterator[None]:
        """Mengelola siklus hidup aplikasi FastAPI (preload & warm-up model saat startup).

        Args:
            fastapi_application: Instance aplikasi FastAPI yang sedang dijalankan.
        """
        module_logger.info("Melakukan booting dan inisialisasi awal TwoStageShelfLifePredictor...")
        try:
            _ = get_global_two_stage_predictor()
            module_logger.info(
                "Layanan FastAPI ML Service siap melayani HTTP requests (Target latensi < 100 ms)."
            )
        except (FileNotFoundError, RuntimeError) as startup_model_error:
            # --- Penanganan Bobot Produksi Belum Terpasang Saat Booting ---
            # Server tetap menyala agar healthcheck dapat diakses, sedangkan endpoint prediksi akan mengembalikan HTTP 503.
            module_logger.error(
                "Bobot model produksi belum siap saat startup (%s). Endpoint prediksi akan mengembalikan HTTP 503.",
                str(startup_model_error),
            )
        yield

    app = FastAPI(
        title="Food Shelf-Life Predictor Internal ML Service",
        description="Layanan inferensi machine learning internal untuk deteksi bahan pangan dan estimasi masa simpan.",
        version="1.0.0",
        lifespan=fastapi_application_lifespan,
    )

    @app.get("/internal/v1/health")
    def health_check_endpoint() -> Dict[str, Any]:
        """Endpoint internal untuk memverifikasi kesiapan layanan ML beserta status bobot model."""
        predictor_instance: Optional[TwoStageShelfLifePredictor] = _GLOBAL_PREDICTOR_INSTANCE
        if predictor_instance is None:
            active_vision_engine: str = "none"
            is_regressor_loaded: bool = False
        else:
            if predictor_instance.onnx_inference_session is not None:
                active_vision_engine = "onnx"
            elif predictor_instance.mobilenet_model_instance is not None:
                active_vision_engine = "pytorch"
            else:
                active_vision_engine = "none"
            is_regressor_loaded = predictor_instance.shelf_life_regressor_pipeline is not None

        return {
            "status": "ok",
            "service": "food-ml-service",
            "model_loaded": active_vision_engine != "none" and is_regressor_loaded,
            "vision_engine": active_vision_engine,
            "regressor_loaded": is_regressor_loaded,
        }

    @app.post(
        "/internal/v1/predictions/predict-image",
        response_model=PredictionResponse,
        status_code=status.HTTP_200_OK,
        summary="Prediksi Bahan Pangan dan Estimasi Masa Simpan",
        tags=["Predictions"],
    )
    def predict_image_endpoint(
        image: UploadFile = File(..., description="Citra bahan pangan (JPG/PNG/WEBP, maks 5 MB)"),
    ) -> PredictionResponse:
        """Menerima berkas citra pangan dan mengembalikan rekomendasi masa simpan 3 lokasi sesuai API Contract v1.0.0.

        Didefinisikan sebagai fungsi sinkron (def) agar FastAPI menjalankannya pada worker threadpool
        sehingga validasi Pillow dan inferensi CPU-bound tidak memblokir event loop ASGI.

        Args:
            image: Berkas citra dari payload multipart/form-data.

        Returns:
            Objek PredictionResponse tervalidasi skema Pydantic v2.
        """
        # --- 1. Validasi Ekstensi dan Format MIME Berkas ---
        original_filename: str = image.filename or ""
        file_extension_suffix: str = Path(original_filename).suffix.lower()
        allowed_extensions_set: set[str] = {".jpg", ".jpeg", ".png", ".webp"}

        if file_extension_suffix not in allowed_extensions_set:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Format ekstensi berkas '{file_extension_suffix}' tidak didukung. Harap unggah berkas berekstensi .jpg, .jpeg, .png, atau .webp.",
            )

        if image.content_type not in ALLOWED_IMAGE_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"MIME type '{image.content_type}' tidak didukung. Harap unggah format JPG, PNG, atau WEBP.",
            )

        # --- 2. Validasi Ukuran Berkas Byte (Kosong & Maks 5 MB) ---
        # Membaca maksimal 5 MB + 1 byte agar payload raksasa tidak memenuhi RAM sebelum ditolak.
        raw_image_bytes_content: bytes = image.file.read(MAXIMUM_IMAGE_SIZE_BYTES + 1)

        if len(raw_image_bytes_content) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Berkas citra yang diunggah kosong (0 byte).",
            )

        if len(raw_image_bytes_content) > MAXIMUM_IMAGE_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ukuran berkas citra melebihi batas maksimal 5 MB.",
            )

        # --- 3. Validasi & Decode Citra Sekali Saja (Single-Pass Pillow Decode) ---
        # Menghindari dua kali decode byte JPEG/PNG yang mahal pada foto kamera HP beresolusi tinggi.
        try:
            decoded_pil_image: Image.Image = Image.open(io.BytesIO(raw_image_bytes_content))
            decoded_pil_image.load()
        except Exception as image_verification_error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Berkas yang diunggah bukan citra yang valid atau rusak: {str(image_verification_error)}",
            )

        # --- 4. Eksekusi Inferensi Pipeline Dua Tahap ---
        try:
            predictor_service_instance = get_global_two_stage_predictor()
            prediction_response_dictionary = (
                predictor_service_instance.predict_shelf_life_from_image_bytes(
                    raw_image_input=decoded_pil_image,
                )
            )
            return PredictionResponse(**prediction_response_dictionary)
        except HTTPException:
            raise
        except (FileNotFoundError, RuntimeError) as unavailable_model_error:
            # --- Penolakan HTTP 503 Apabila Bobot Produksi (.pt/.onnx atau .joblib) Belum Terpasang ---
            # Mencegah server mengembalikan HTTP 200 dengan bobot acak atau HTTP 500 yang ambigu.
            module_logger.error("Model produksi belum tersedia untuk inferensi: %s", str(unavailable_model_error))
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Layanan prediksi belum siap karena bobot model produksi (.pt/.onnx atau .joblib) "
                    f"belum terpasang pada ml/models/: {unavailable_model_error}"
                ),
            )
        except Exception as prediction_error:
            module_logger.error("Terjadi kegagalan selama inferensi: %s", str(prediction_error))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Gagal memproses inferensi citra: {str(prediction_error)}",
            )
        finally:
            decoded_pil_image.close()

except ImportError:
    app = None
    module_logger.info("FastAPI tidak terdeteksi. Endpoint HTTP API dinonaktifkan.")


# --- Antarmuka Command-Line (CLI Testing) ---
if __name__ == "__main__":
    import argparse

    command_line_parser = argparse.ArgumentParser(
        description="Pengujian Inferensi Dua Tahap Food Shelf-Life Predictor"
    )
    command_line_parser.add_argument(
        "--image",
        type=str,
        required=False,
        default=None,
        help="Path berkas citra pangan untuk diuji inferensi.",
    )
    command_line_parser.add_argument(
        "--storage",
        type=str,
        default="chiller",
        choices=["chiller", "freezer", "pantry"],
        help="Lokasi penyimpanan pangan (default: chiller).",
    )
    command_line_parser.add_argument(
        "--serve",
        action="store_true",
        help="Jalankan server HTTP FastAPI internal pada localhost:8000.",
    )

    parsed_arguments = command_line_parser.parse_args()

    if parsed_arguments.serve:
        try:
            import uvicorn

            print("Menjalankan server FastAPI internal pada http://0.0.0.0:8000...")
            uvicorn.run("ml.src.inference:app", host="0.0.0.0", port=8000, reload=True)
        except ImportError:
            print("Paket 'uvicorn' belum terpasang. Harap jalankan: pip install uvicorn")
    elif parsed_arguments.image:
        test_image_file_path = Path(parsed_arguments.image)
        if not test_image_file_path.exists():
            print(f"Berkas citra tidak ditemukan: {test_image_file_path}")
        else:
            predictor = TwoStageShelfLifePredictor()
            result = predictor.predict_shelf_life_from_image_bytes(
                raw_image_input=test_image_file_path,
            )
            print("\n=== HASIL INFERENSI DUA TAHAP (3 STORAGE LOCATIONS) ===")
            print(json.dumps(result, indent=2))
            if hasattr(predictor, "last_inference_metrics"):
                metrics = predictor.last_inference_metrics
                print("\n=== RINCIAN LATENSI INFERENSI (CPU) ===")
                print(f"  • Mesin Inferensi Vision         : {metrics.get('inference_engine', 'Unknown')}")
                print(f"  • Tahap 1 (Vision Latency)       : {metrics['vision_latency_ms']:.2f} ms")
                print(f"  • Tahap 2 (Regresi Batch 3-Loc)  : {metrics['regression_latency_ms']:.2f} ms")
                print(f"  • Total Pipeline Latency         : {metrics['total_latency_ms']:.2f} ms")
    else:
        print("Gunakan argumen --image <path> untuk menguji inferensi atau --serve untuk menjalankan server API.")
