"""Rangkaian pengujian otomatis (Automated PyTest Suite) untuk FastAPI Internal Service (:8000).

Modul ini menguji kepatuhan kontrak API v1.0.0, validasi keamanan berkas multipart,
skema respon Pydantic v2, serta guardrails keamanan pangan sesuai spesifikasi GitHub Task #15:
- [x] Endpoint POST /internal/v1/predictions/predict-image di port 8000
- [x] Validasi ukuran berkas byte (maksimal 5 MB)
- [x] Validasi berkas citra kosong (0 byte)
- [x] Validasi penolakan format tidak didukung (.txt, .pdf)
- [x] Validasi keabsahan gambar via Pillow Image.open().verify()
- [x] Penolakan field form-data yang hilang (HTTP 422)
- [x] Verifikasi struktur data respon Pydantic v2 (detected_food, confidence, freshness_score,
      ingredient_state, estimated_days_left, safe_window, is_spoiled, storage_recommendations)
"""

import io
import json
import sys
from pathlib import Path
from typing import Any, Dict, Generator, List
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest
import torch
from fastapi.testclient import TestClient
from PIL import Image

# --- Memastikan Root Proyek Terdaftar pada sys.path (Kompatibel dengan CI working-directory: ml) ---
_PROJECT_ROOT_DIRECTORY: Path = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT_DIRECTORY) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT_DIRECTORY))

import ml.src.inference as inference_module
from ml.src.inference import (
    MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS,
    MAXIMUM_IMAGE_SIZE_BYTES,
    PredictionResponse,
    TwoStageShelfLifePredictor,
    app,
    preprocess_pil_image_to_onnx_numpy,
)
from ml.src.preprocess import (
    IMAGENET_NORMALIZATION_MEAN,
    IMAGENET_NORMALIZATION_STD,
    build_soft_freshness_target_vector,
    get_image_transform_pipeline,
    load_and_standardize_image,
    validate_dataset_classes_against_labels,
)
from ml.src.split_and_organize_processed import (
    extract_image_group_id,
    perform_stratified_split_on_class,
)
from ml.src.tabular_preprocess import (
    FoodSafetyGuardrailRegressor,
    LocationRoutedShelfLifeRegressor,
    compute_zero_guardrail_mask,
    engineer_shelflife_features,
)
from ml.src.train import fit_vision_calibration_parameters_numpy


def generate_in_memory_test_image_bytes(
    image_format: str = "JPEG",
    image_width: int = 224,
    image_height: int = 224,
    color_rgb: tuple[int, int, int] = (255, 0, 0),
) -> bytes:
    """Menghasilkan byte citra sintetis dalam memori untuk pengujian tanpa ketergantungan file lokal.

    Args:
        image_format: Format kompresi citra ('JPEG', 'PNG', atau 'WEBP').
        image_width: Lebar citra dalam piksel.
        image_height: Tinggi citra dalam piksel.
        color_rgb: Nilai warna RGB piksel citra.

    Returns:
        Byte data mentah citra sintetis siap dikirim via multipart/form-data.
    """
    # --- Pembuatan Objek Citra In-Memory via Pillow ---
    synthetic_pil_image = Image.new("RGB", (image_width, image_height), color=color_rgb)
    byte_stream_buffer = io.BytesIO()
    synthetic_pil_image.save(byte_stream_buffer, format=image_format)
    return byte_stream_buffer.getvalue()


@pytest.fixture(scope="module")
def api_test_client() -> Generator[TestClient, None, None]:
    """Menyediakan fixture TestClient FastAPI untuk pengujian endpoint HTTP internal.

    Event startup app di-patch dengan mock predictor agar test suite tetap berjalan aman
    di lingkungan CI/CD yang belum menyertakan berkas bobot model terlatih (.pt/.onnx).
    """
    with patch("ml.src.inference.get_global_two_stage_predictor") as mock_startup_predictor:
        mock_startup_predictor.return_value = MagicMock()
        with TestClient(app) as test_client_instance:
            yield test_client_instance


# ==============================================================================
# 1. PENGUJIAN HEALTH CHECK ENDPOINT
# ==============================================================================
def test_internal_health_check_endpoint(api_test_client: TestClient) -> None:
    """Menguji endpoint health check GET /internal/v1/health harus mengembalikan status OK."""
    # --- Eksekusi Request GET ke Health Endpoint ---
    health_check_response = api_test_client.get("/internal/v1/health")

    # --- Verifikasi Status Code dan Struktur Respon ---
    assert health_check_response.status_code == 200
    response_json_payload = health_check_response.json()
    assert response_json_payload.get("status") == "ok"
    assert response_json_payload.get("service") == "food-ml-service"


# ==============================================================================
# 2. PENGUJIAN VALIDASI KEAMANAN BERKAS MULTIPART (SECURITY CHECKS)
# ==============================================================================
def test_predict_image_missing_image_field(api_test_client: TestClient) -> None:
    """Menguji penolakan request multipart jika field 'image' tidak disertakan (HTTP 422)."""
    # --- Mengirim Payload Kosong Tanpa Field 'image' ---
    api_response = api_test_client.post(
        "/internal/v1/predictions/predict-image",
        files={},
    )

    # --- Verifikasi Penolakan Otomatis oleh Validasi FastAPI / Pydantic (HTTP 422) ---
    assert api_response.status_code == 422
    response_details = api_response.json().get("detail", [])
    assert any("image" in str(error_location) for error_item in response_details for error_location in error_item.get("loc", []))


def test_predict_image_empty_file_bytes(api_test_client: TestClient) -> None:
    """Menguji penolakan berkas citra kosong berukuran 0 byte (HTTP 400)."""
    # --- Membuat File Kosong 0 Byte dengan Ekstensi JPG Valid ---
    empty_file_bytes: bytes = b""
    multipart_files_payload = {
        "image": ("empty_image.jpg", empty_file_bytes, "image/jpeg")
    }

    # --- Eksekusi Request POST ---
    api_response = api_test_client.post(
        "/internal/v1/predictions/predict-image",
        files=multipart_files_payload,
    )

    # --- Verifikasi Penolakan Berkas Kosong dengan HTTP 400 Bad Request ---
    assert api_response.status_code == 400
    assert "kosong" in api_response.json().get("detail", "").lower()


def test_predict_image_unsupported_format_txt(api_test_client: TestClient) -> None:
    """Menguji penolakan berkas teks berekstensi .txt (HTTP 400)."""
    # --- Membuat Berkas Teks Bukan Gambar ---
    text_content_bytes: bytes = b"Ini adalah berkas teks biasa, bukan citra pangan."
    multipart_files_payload = {
        "image": ("catatan.txt", text_content_bytes, "text/plain")
    }

    # --- Eksekusi Request POST ---
    api_response = api_test_client.post(
        "/internal/v1/predictions/predict-image",
        files=multipart_files_payload,
    )

    # --- Verifikasi Penolakan Format Tidak Didukung (HTTP 400) ---
    assert api_response.status_code == 400
    assert "tidak didukung" in api_response.json().get("detail", "").lower()


def test_predict_image_unsupported_format_pdf(api_test_client: TestClient) -> None:
    """Menguji penolakan berkas dokumen berekstensi .pdf (HTTP 400)."""
    # --- Membuat Berkas Header PDF Palsu ---
    fake_pdf_bytes: bytes = b"%PDF-1.5 fake pdf content for security testing"
    multipart_files_payload = {
        "image": ("laporan.pdf", fake_pdf_bytes, "application/pdf")
    }

    # --- Eksekusi Request POST ---
    api_response = api_test_client.post(
        "/internal/v1/predictions/predict-image",
        files=multipart_files_payload,
    )

    # --- Verifikasi Penolakan Dokumen PDF (HTTP 400) ---
    assert api_response.status_code == 400
    assert "tidak didukung" in api_response.json().get("detail", "").lower()


def test_predict_image_corrupt_non_image_bytes(api_test_client: TestClient) -> None:
    """Menguji penolakan berkas korup yang menyamar sebagai .jpg tetapi byte isinya bukan gambar (HTTP 400 via Pillow verify)."""
    # --- Membuat Berkas Rusak Bertopeng Ekstensi .jpg dan MIME image/jpeg ---
    corrupted_random_bytes: bytes = b"RIFF\x00\x00\x00\x00FAKEJPEGDATAINVALIDBYTESNOTANIMAGE"
    multipart_files_payload = {
        "image": ("fake_image.jpg", corrupted_random_bytes, "image/jpeg")
    }

    # --- Eksekusi Request POST ---
    api_response = api_test_client.post(
        "/internal/v1/predictions/predict-image",
        files=multipart_files_payload,
    )

    # --- Verifikasi Penolakan Berkas Korup oleh Pillow Image.open().verify() (HTTP 400) ---
    assert api_response.status_code == 400
    error_detail_message: str = api_response.json().get("detail", "").lower()
    assert "bukan citra yang valid" in error_detail_message or "rusak" in error_detail_message


def test_predict_image_file_size_exceeds_5mb(api_test_client: TestClient) -> None:
    """Menguji penolakan berkas citra berukuran > 5 MB (HTTP 400)."""
    # --- Membuat Ukuran Berkas Melebihi Batas 5 MB (5.1 MB) ---
    oversized_file_byte_count: int = MAXIMUM_IMAGE_SIZE_BYTES + (100 * 1024)
    oversized_dummy_bytes: bytes = b"a" * oversized_file_byte_count

    multipart_files_payload = {
        "image": ("large_food_image.jpg", oversized_dummy_bytes, "image/jpeg")
    }

    # --- Eksekusi Request POST ---
    api_response = api_test_client.post(
        "/internal/v1/predictions/predict-image",
        files=multipart_files_payload,
    )

    # --- Verifikasi Penolakan Ukuran Melebihi Batas (HTTP 400) ---
    assert api_response.status_code == 400
    assert "melebihi batas maksimal 5 mb" in api_response.json().get("detail", "").lower()


# ==============================================================================
# 3. PENGUJIAN SKENARIO VALID CITRA & VALIDASI SKEMA PYDANTIC V2
# ==============================================================================
def test_predict_image_with_valid_jpeg_payload(api_test_client: TestClient) -> None:
    """Menguji penerimaan berkas JPEG valid dan kepatuhan penuh terhadap skema Pydantic v2."""
    # --- 1. Persiapan Citra Sintetis JPEG Valid ---
    valid_jpeg_image_bytes = generate_in_memory_test_image_bytes(
        image_format="JPEG",
        image_width=224,
        image_height=224,
    )
    multipart_files_payload = {
        "image": ("fresh_tomato.jpg", valid_jpeg_image_bytes, "image/jpeg")
    }

    # --- 2. Mocking Prediktor Dua Tahap untuk Pengujian Unit Terisolasi & Cepat ---
    mock_prediction_result_dictionary: Dict[str, Any] = {
        "detected_food": "Tomato",
        "confidence": 0.9452,
        "freshness_score": 0.8875,
        "ingredient_state": "Fresh",
        "estimated_days_left": 7,
        "safe_window": {
            "min_days": 5,
            "max_days": 10,
        },
        "is_spoiled": False,
        "storage_recommendations": [
            {"storage_location": "freezer", "estimated_days_left": 30},
            {"storage_location": "chiller", "estimated_days_left": 7},
            {"storage_location": "pantry", "estimated_days_left": 3},
        ],
    }

    with patch("ml.src.inference.get_global_two_stage_predictor") as mock_get_predictor:
        mock_predictor_instance = MagicMock()
        mock_predictor_instance.predict_shelf_life_from_image_bytes.return_value = (
            mock_prediction_result_dictionary
        )
        mock_get_predictor.return_value = mock_predictor_instance

        # --- 3. Eksekusi Request POST ---
        api_response = api_test_client.post(
            "/internal/v1/predictions/predict-image",
            files=multipart_files_payload,
        )

    # --- 4. Verifikasi Respon HTTP 200 OK ---
    assert api_response.status_code == 200
    response_json_payload = api_response.json()

    # --- 5. Validasi Validitas Struktur Melalui Pydantic v2 Model ---
    validated_pydantic_response = PredictionResponse(**response_json_payload)

    assert validated_pydantic_response.detected_food == "Tomato"
    assert 0.0 <= validated_pydantic_response.confidence <= 1.0
    assert 0.0 <= validated_pydantic_response.freshness_score <= 1.0
    assert validated_pydantic_response.ingredient_state == "Fresh"
    assert validated_pydantic_response.estimated_days_left >= 0
    assert validated_pydantic_response.safe_window.min_days >= 0
    assert validated_pydantic_response.safe_window.max_days >= validated_pydantic_response.safe_window.min_days
    assert validated_pydantic_response.is_spoiled is False

    # Verifikasi ketiga lokasi penyimpanan acuan tersedia
    returned_storage_locations = [
        item.storage_location for item in validated_pydantic_response.storage_recommendations
    ]
    assert "freezer" in returned_storage_locations
    assert "chiller" in returned_storage_locations
    assert "pantry" in returned_storage_locations


def test_predict_image_with_valid_png_payload(api_test_client: TestClient) -> None:
    """Menguji penerimaan berkas PNG valid dan memverifikasi integritas tipe data respon."""
    # --- Persiapan Citra Sintetis PNG Valid ---
    valid_png_image_bytes = generate_in_memory_test_image_bytes(
        image_format="PNG",
        image_width=224,
        image_height=224,
    )
    multipart_files_payload = {
        "image": ("crisp_apple.png", valid_png_image_bytes, "image/png")
    }

    mock_prediction_result_dictionary: Dict[str, Any] = {
        "detected_food": "Apple",
        "confidence": 0.9120,
        "freshness_score": 0.7500,
        "ingredient_state": "Fresh",
        "estimated_days_left": 25,
        "safe_window": {
            "min_days": 20,
            "max_days": 35,
        },
        "is_spoiled": False,
        "storage_recommendations": [
            {"storage_location": "freezer", "estimated_days_left": 180},
            {"storage_location": "chiller", "estimated_days_left": 25},
            {"storage_location": "pantry", "estimated_days_left": 14},
        ],
    }

    with patch("ml.src.inference.get_global_two_stage_predictor") as mock_get_predictor:
        mock_predictor_instance = MagicMock()
        mock_predictor_instance.predict_shelf_life_from_image_bytes.return_value = (
            mock_prediction_result_dictionary
        )
        mock_get_predictor.return_value = mock_predictor_instance

        api_response = api_test_client.post(
            "/internal/v1/predictions/predict-image",
            files=multipart_files_payload,
        )

    assert api_response.status_code == 200
    response_json_payload = api_response.json()
    validated_response = PredictionResponse(**response_json_payload)
    assert validated_response.detected_food == "Apple"
    assert validated_response.ingredient_state == "Fresh"
    assert validated_response.is_spoiled is False


def test_predict_image_spoiled_food_guardrails(api_test_client: TestClient) -> None:
    """Menguji guardrails keamanan pangan ketika bahan terdeteksi busuk (freshness_score < 0.30)."""
    # --- Persiapan Citra Masukan ---
    valid_jpeg_image_bytes = generate_in_memory_test_image_bytes(image_format="JPEG")
    multipart_files_payload = {
        "image": ("rotten_banana.jpg", valid_jpeg_image_bytes, "image/jpeg")
    }

    # Hasil inferensi dengan skor kesegaran rendah (0.15 < 0.30)
    mock_spoiled_result_dictionary: Dict[str, Any] = {
        "detected_food": "Banana",
        "confidence": 0.8920,
        "freshness_score": 0.1500,
        "ingredient_state": "Rotten",
        "estimated_days_left": 0,
        "safe_window": {
            "min_days": 0,
            "max_days": 0,
        },
        "is_spoiled": True,
        "storage_recommendations": [
            {"storage_location": "freezer", "estimated_days_left": 0},
            {"storage_location": "chiller", "estimated_days_left": 0},
            {"storage_location": "pantry", "estimated_days_left": 0},
        ],
    }

    with patch("ml.src.inference.get_global_two_stage_predictor") as mock_get_predictor:
        mock_predictor_instance = MagicMock()
        mock_predictor_instance.predict_shelf_life_from_image_bytes.return_value = (
            mock_spoiled_result_dictionary
        )
        mock_get_predictor.return_value = mock_predictor_instance

        api_response = api_test_client.post(
            "/internal/v1/predictions/predict-image",
            files=multipart_files_payload,
        )

    # --- Verifikasi Kebijakan Keamanan Makanan (Food Safety Guardrail) ---
    assert api_response.status_code == 200
    response_json_payload = api_response.json()
    validated_response = PredictionResponse(**response_json_payload)

    assert validated_response.is_spoiled is True
    assert validated_response.ingredient_state == "Rotten"
    assert validated_response.estimated_days_left == 0
    assert validated_response.safe_window.min_days == 0
    assert validated_response.safe_window.max_days == 0


# ==============================================================================
# 4. PENGUJIAN FAIL-FAST KEAMANAN MODEL (TANPA BOBOT .PT / .ONNX / .JOBLIB)
# ==============================================================================
def test_predictor_raises_file_not_found_when_vision_weights_missing(tmp_path: Path) -> None:
    """Memastikan TwoStageShelfLifePredictor langsung melempar FileNotFoundError jika .pt dan .onnx tidak tersedia."""
    # --- Mengarahkan Path Checkpoint ke Lokasi yang Tidak Ada ---
    missing_checkpoint_path: Path = tmp_path / "nonexistent_mobilenet_weights.pt"

    # --- Verifikasi Penolakan Fail-Fast (Tanpa Fallback Bobot Acak) ---
    with pytest.raises(FileNotFoundError):
        TwoStageShelfLifePredictor(mobilenet_checkpoint_file_path=missing_checkpoint_path)


def test_predictor_raises_file_not_found_when_regressor_weights_missing(tmp_path: Path) -> None:
    """Memastikan TwoStageShelfLifePredictor langsung melempar FileNotFoundError jika .joblib regresi tidak tersedia."""
    # --- Mengisolasi Pengujian Regressor dengan Melewati Pemuatan Model Vision ---
    missing_regressor_path: Path = tmp_path / "nonexistent_shelflife_regressor.joblib"

    # --- Verifikasi Penolakan Fail-Fast (Tanpa Fallback Formula Biologis Cadangan) ---
    with patch.object(TwoStageShelfLifePredictor, "_load_vision_classifier_model", return_value=None):
        with pytest.raises(FileNotFoundError):
            TwoStageShelfLifePredictor(shelf_life_regressor_file_path=missing_regressor_path)


def test_predict_image_returns_503_when_model_weights_missing(api_test_client: TestClient) -> None:
    """Memastikan endpoint prediksi mengembalikan HTTP 503 Service Unavailable ketika bobot produksi belum terpasang."""
    # --- Persiapan Citra Sintetis JPEG Valid ---
    valid_jpeg_image_bytes: bytes = generate_in_memory_test_image_bytes(image_format="JPEG")
    multipart_files_payload = {
        "image": ("fresh_apple.jpg", valid_jpeg_image_bytes, "image/jpeg")
    }

    # --- Simulasi Kondisi Bobot Produksi (.pt/.onnx atau .joblib) Belum Terpasang ---
    with patch(
        "ml.src.inference.get_global_two_stage_predictor",
        side_effect=FileNotFoundError("Berkas bobot model produksi tidak ditemukan."),
    ):
        api_response = api_test_client.post(
            "/internal/v1/predictions/predict-image",
            files=multipart_files_payload,
        )

    # --- Verifikasi Respon HTTP 503 Service Unavailable ---
    assert api_response.status_code == 503
    error_detail_message: str = api_response.json().get("detail", "").lower()
    assert "belum siap" in error_detail_message or "ml/models/" in error_detail_message


# ==============================================================================
# 5. PENGUJIAN HEALTH CHECK DETAIL (MODEL BELUM DIMUAT VS SUDAH DIMUAT)
# ==============================================================================
def test_health_check_reports_unloaded_when_models_missing(api_test_client: TestClient) -> None:
    """Memastikan /internal/v1/health melaporkan model_loaded=False saat bobot belum dimuat."""
    with patch.object(inference_module, "_GLOBAL_PREDICTOR_INSTANCE", None):
        health_response = api_test_client.get("/internal/v1/health")

    assert health_response.status_code == 200
    health_payload: Dict[str, Any] = health_response.json()
    assert health_payload["status"] == "ok"
    assert health_payload["service"] == "food-ml-service"
    assert health_payload["model_loaded"] is False
    assert health_payload["vision_engine"] == "none"
    assert health_payload["regressor_loaded"] is False


def test_health_check_reports_onnx_and_regressor_loaded(api_test_client: TestClient) -> None:
    """Memastikan /internal/v1/health melaporkan model_loaded=True dan vision_engine='onnx' saat siap."""
    mock_loaded_predictor = MagicMock()
    mock_loaded_predictor.onnx_inference_session = MagicMock()
    mock_loaded_predictor.mobilenet_model_instance = None
    mock_loaded_predictor.shelf_life_regressor_pipeline = MagicMock()

    with patch.object(inference_module, "_GLOBAL_PREDICTOR_INSTANCE", mock_loaded_predictor):
        health_response = api_test_client.get("/internal/v1/health")

    assert health_response.status_code == 200
    health_payload: Dict[str, Any] = health_response.json()
    assert health_payload["model_loaded"] is True
    assert health_payload["vision_engine"] == "onnx"
    assert health_payload["regressor_loaded"] is True


# ==============================================================================
# 6. PENGUJIAN NYATA PIPELINE STAGE 1 + STAGE 2, BOUNDARY 0.296, & CLAMP 3650
# ==============================================================================
class _ConstantValueRegressorStub:
    """Estimator stub sederhana yang mengembalikan nilai prediksi konstan untuk pengujian unit terisolasi."""

    def __init__(self, constant_predicted_days: float) -> None:
        self.constant_predicted_days: float = constant_predicted_days

    def predict(self, input_features_dataframe: pd.DataFrame) -> np.ndarray:
        """Mengembalikan array prediksi konstan sepanjang jumlah baris masukan."""
        return np.full(len(input_features_dataframe), self.constant_predicted_days, dtype=np.float64)


def _create_lightweight_predictor_with_real_labels(
    stub_regressor_pipeline: Any,
    stub_onnx_session: Any = None,
) -> TwoStageShelfLifePredictor:
    """Membangun instance TwoStageShelfLifePredictor nyata dengan labels.json asli tanpa file .pt/.joblib."""
    predictor_instance: TwoStageShelfLifePredictor = object.__new__(TwoStageShelfLifePredictor)
    predictor_instance.labels_configuration_path = (
        _PROJECT_ROOT_DIRECTORY / "ml" / "data" / "labels.json"
    )
    predictor_instance.hardware_computing_device = torch.device("cpu")
    predictor_instance.inference_transform_pipeline = get_image_transform_pipeline("inference")
    predictor_instance.onnx_inference_session = stub_onnx_session
    predictor_instance.onnx_input_binding_name = "input_image_tensor" if stub_onnx_session is not None else None
    predictor_instance.mobilenet_model_instance = None
    predictor_instance.shelf_life_regressor_pipeline = stub_regressor_pipeline
    predictor_instance._load_labels_configuration()
    return predictor_instance


def test_stage_two_batch_estimation_enforces_forbidden_zones_and_allows_carrot_cucumber_pantry() -> None:
    """Memastikan Beef/Chicken pantry & Cucumber freezer = 0 hari, sedangkan Carrot/Cucumber pantry > 0 hari."""
    guarded_regressor = FoodSafetyGuardrailRegressor(estimator=_ConstantValueRegressorStub(10.0))
    predictor_instance = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=guarded_regressor
    )

    # --- 1. Beef segar: pantry wajib 0 hari (baseline=0 & Meat >= 10°C), freezer & chiller > 0 ---
    beef_recommendations: List[Dict[str, Any]] = (
        predictor_instance.execute_stage_two_batch_shelf_life_estimation(
            detected_food="Beef",
            freshness_score=0.85,
        )
    )
    beef_days_by_location: Dict[str, int] = {
        item["storage_location"]: item["estimated_days_left"] for item in beef_recommendations
    }
    assert beef_days_by_location["pantry"] == 0
    assert beef_days_by_location["chiller"] > 0
    assert beef_days_by_location["freezer"] > 0

    # --- 2. Cucumber segar: freezer wajib 0 hari (baseline=0), chiller & pantry > 0 ---
    cucumber_recommendations: List[Dict[str, Any]] = (
        predictor_instance.execute_stage_two_batch_shelf_life_estimation(
            detected_food="Cucumber",
            freshness_score=0.85,
        )
    )
    cucumber_days_by_location: Dict[str, int] = {
        item["storage_location"]: item["estimated_days_left"] for item in cucumber_recommendations
    }
    assert cucumber_days_by_location["freezer"] == 0
    assert cucumber_days_by_location["chiller"] > 0
    assert cucumber_days_by_location["pantry"] > 0

    # --- 3. Carrot segar: seluruh 3 lokasi (termasuk pantry) > 0 hari ---
    carrot_recommendations: List[Dict[str, Any]] = (
        predictor_instance.execute_stage_two_batch_shelf_life_estimation(
            detected_food="Carrot",
            freshness_score=0.85,
        )
    )
    carrot_days_by_location: Dict[str, int] = {
        item["storage_location"]: item["estimated_days_left"] for item in carrot_recommendations
    }
    assert carrot_days_by_location["pantry"] > 0


def test_stage_two_batch_estimation_clamps_upper_bound_to_3650() -> None:
    """Memastikan prediksi ekstrem > 3650 hari dibatasi ke <= 3650 agar lolos validasi Ktor."""
    extreme_regressor = FoodSafetyGuardrailRegressor(estimator=_ConstantValueRegressorStub(9999.9))
    predictor_instance = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=extreme_regressor
    )

    recommendations_list: List[Dict[str, Any]] = (
        predictor_instance.execute_stage_two_batch_shelf_life_estimation(
            detected_food="Apple",
            freshness_score=0.95,
        )
    )
    for recommendation_item in recommendations_list:
        assert recommendation_item["estimated_days_left"] == MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS


def test_predict_shelf_life_boundary_freshness_0296_marked_rotten_and_zero_days() -> None:
    """Memastikan skor kesegaran 0.296 (< 0.30) tidak dibulatkan naik menjadi 0.30 sebelum guardrail."""
    # --- 1. Buat Logits ONNX Sintetis untuk Tomato dengan Fresh=0.296 & Rotten=0.704 ---
    # Indeks Fresh_Tomato = 9, Rotten_Tomato = 19 di labels.json
    synthetic_probabilities = np.full(20, 1e-9, dtype=np.float64)
    synthetic_probabilities[9] = 0.296
    synthetic_probabilities[19] = 0.704
    synthetic_logits: np.ndarray = np.log(synthetic_probabilities).astype(np.float32)[np.newaxis, :]

    stub_onnx_session = MagicMock()
    stub_onnx_session.run.return_value = [synthetic_logits]

    guarded_regressor = FoodSafetyGuardrailRegressor(estimator=_ConstantValueRegressorStub(12.0))
    predictor_instance = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=guarded_regressor,
        stub_onnx_session=stub_onnx_session,
    )

    # --- 2. Jalankan Alur Nyata predict_shelf_life_from_image_bytes (Tanpa Mock Hasil) ---
    valid_jpeg_bytes: bytes = generate_in_memory_test_image_bytes(image_format="JPEG")
    prediction_result: Dict[str, Any] = predictor_instance.predict_shelf_life_from_image_bytes(
        raw_image_input=valid_jpeg_bytes
    )

    # --- 3. Validasi Skema Pydantic & Ketegasan Guardrail < 0.30 ---
    validated_prediction = PredictionResponse(**prediction_result)
    assert validated_prediction.detected_food == "Tomato"
    assert validated_prediction.freshness_score == pytest.approx(0.296, abs=1e-3)
    assert validated_prediction.is_spoiled is True
    assert validated_prediction.ingredient_state == "Rotten"
    assert validated_prediction.estimated_days_left == 0
    assert validated_prediction.safe_window.min_days == 0
    assert validated_prediction.safe_window.max_days == 0
    assert all(
        item.estimated_days_left == 0 for item in validated_prediction.storage_recommendations
    )


def test_predict_shelf_life_boundary_029996_never_serializes_as_030() -> None:
    """Memastikan skor busuk 0.29996 tetap terserialisasi < 0.30 (0.2999) agar selaras dengan is_spoiled=True."""
    synthetic_probabilities = np.full(20, 1e-9, dtype=np.float64)
    synthetic_probabilities[9] = 0.29996
    synthetic_probabilities[19] = 0.70004
    synthetic_logits: np.ndarray = np.log(synthetic_probabilities).astype(np.float32)[np.newaxis, :]

    stub_onnx_session = MagicMock()
    stub_onnx_session.run.return_value = [synthetic_logits]

    guarded_regressor = FoodSafetyGuardrailRegressor(estimator=_ConstantValueRegressorStub(12.0))
    predictor_instance = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=guarded_regressor,
        stub_onnx_session=stub_onnx_session,
    )

    valid_jpeg_bytes: bytes = generate_in_memory_test_image_bytes(image_format="JPEG")
    prediction_result: Dict[str, Any] = predictor_instance.predict_shelf_life_from_image_bytes(
        raw_image_input=valid_jpeg_bytes
    )

    validated_prediction = PredictionResponse(**prediction_result)
    assert validated_prediction.is_spoiled is True
    assert validated_prediction.freshness_score == 0.2999
    assert validated_prediction.freshness_score < 0.30
    assert validated_prediction.ingredient_state == "Rotten"
    assert validated_prediction.estimated_days_left == 0
    assert all(
        item.estimated_days_left == 0 for item in validated_prediction.storage_recommendations
    )


# ==============================================================================
# 7. PENGUJIAN NYATA TABULAR_PREPROCESS.PY & GUARDRAIL KEAMANAN PANGAN
# ==============================================================================
def test_compute_zero_guardrail_mask_and_regressor_for_animal_danger_and_boundaries() -> None:
    """Menguji compute_zero_guardrail_mask dan FoodSafetyGuardrailRegressor pada edge cases kritis."""
    evaluation_rows_dataframe = pd.DataFrame(
        [
            # 0. Beef pada suhu >= 10°C (zona bahaya) -> WAJIB 0
            {
                "commodity": "Beef",
                "category": "Meat",
                "storage_location": "pantry",
                "storage_temp": 10.0,
                "baseline_duration": 4.0,
                "freshness_score": 0.90,
            },
            # 1. Chicken pada suhu ruang 28°C (zona bahaya) -> WAJIB 0
            {
                "commodity": "Chicken",
                "category": "Poultry",
                "storage_location": "pantry",
                "storage_temp": 28.0,
                "baseline_duration": 1.5,
                "freshness_score": 0.95,
            },
            # 2. Tomato dengan freshness 0.296 (< 0.30) -> WAJIB 0
            {
                "commodity": "Tomato",
                "category": "Vegetable",
                "storage_location": "chiller",
                "storage_temp": 4.0,
                "baseline_duration": 6.0,
                "freshness_score": 0.296,
            },
            # 3. Cucumber di freezer (baseline <= 0.0) -> WAJIB 0
            {
                "commodity": "Cucumber",
                "category": "Vegetable",
                "storage_location": "freezer",
                "storage_temp": -18.0,
                "baseline_duration": 0.0,
                "freshness_score": 0.85,
            },
            # 4. Beef di chiller 4°C (aman) -> POSITIF
            {
                "commodity": "Beef",
                "category": "Meat",
                "storage_location": "chiller",
                "storage_temp": 4.0,
                "baseline_duration": 4.0,
                "freshness_score": 0.85,
            },
            # 5. Tomato tepat di ambang 0.30 (SemiFresh, bukan busuk) -> POSITIF
            {
                "commodity": "Tomato",
                "category": "Vegetable",
                "storage_location": "chiller",
                "storage_temp": 4.0,
                "baseline_duration": 6.0,
                "freshness_score": 0.30,
            },
        ]
    )

    guardrail_mask: np.ndarray = compute_zero_guardrail_mask(evaluation_rows_dataframe)
    assert guardrail_mask.tolist() == [True, True, True, True, False, False]

    guarded_regressor = FoodSafetyGuardrailRegressor(estimator=_ConstantValueRegressorStub(14.5))
    guarded_predictions: np.ndarray = guarded_regressor.predict(evaluation_rows_dataframe)
    assert guarded_predictions.tolist() == [0.0, 0.0, 0.0, 0.0, 14.5, 14.5]


# ==============================================================================
# 8. PENGUJIAN PREPROCESS.PY (LETTERBOX ALIGNMENT & VALIDASI LABELS.JSON)
# ==============================================================================
def test_inference_transform_applies_white_letterbox_padding() -> None:
    """Memastikan pipeline inferensi memakai LetterboxImagePadding putih 224x224 tanpa distorsi."""
    wide_red_image = Image.new("RGB", (300, 100), color=(255, 0, 0))
    inference_pipeline = get_image_transform_pipeline("inference")
    transformed_tensor: torch.Tensor = inference_pipeline(wide_red_image)

    assert tuple(transformed_tensor.shape) == (3, 224, 224)

    # Baris paling atas (y=0) harus berupa padding putih ternormalisasi: (1.0 - mean) / std
    expected_white_red_channel: float = (1.0 - IMAGENET_NORMALIZATION_MEAN[0]) / IMAGENET_NORMALIZATION_STD[0]
    assert float(transformed_tensor[0, 0, 112].item()) == pytest.approx(expected_white_red_channel, abs=1e-4)


def test_validate_dataset_classes_against_labels_detects_order_mismatch() -> None:
    """Memastikan validasi urutan kelas ImageFolder menolak ketidakcocokan terhadap labels.json."""
    labels_file_path: Path = _PROJECT_ROOT_DIRECTORY / "ml" / "data" / "labels.json"
    labels_payload: Dict[str, Any] = json.loads(labels_file_path.read_text(encoding="utf-8"))
    index_to_class_map: Dict[str, str] = labels_payload["idx_to_class"]
    valid_ordered_classes: List[str] = [
        index_to_class_map[str(index)] for index in range(len(index_to_class_map))
    ]

    # Urutan resmi harus lolos tanpa error
    validate_dataset_classes_against_labels(valid_ordered_classes, labels_file_path)

    # Urutan tertukar harus langsung melempar ValueError
    swapped_classes: List[str] = [valid_ordered_classes[1], valid_ordered_classes[0], *valid_ordered_classes[2:]]
    with pytest.raises(ValueError):
        validate_dataset_classes_against_labels(swapped_classes, labels_file_path)


# ==============================================================================
# 9. PENGUJIAN PERBAIKAN AKURASI CV (ANTI-LEAKAGE SPLIT, SOFT-TARGET, KALIBRASI)
# ==============================================================================
def test_extract_image_group_id_prevents_roboflow_and_agrifresh_split_leakage() -> None:
    """Memastikan varian augmentasi dari foto induk yang sama tidak bocor lintas Train/Val/Test."""
    rf_variant_a = Path("chicken_train_s12_jpg.rf.858709f7fdb55896234408ac518cb880.jpg")
    rf_variant_b = Path("chicken_test_s12_jpg.rf.0abf118bfb65eb1e4888cd04dd45aa67.jpg")
    assert extract_image_group_id(rf_variant_a) == extract_image_group_id(rf_variant_b)

    af_variant_a = Path("agrifresh_Semi_fresh_banana(4-7)_aug_0_IMG_20251123_105620_HDR.jpg")
    af_variant_b = Path("agrifresh_Semi_fresh_banana(4-7)_aug_101_IMG_20251123_105620_HDR.jpg")
    assert extract_image_group_id(af_variant_a) == extract_image_group_id(af_variant_b)

    synthetic_paths: List[Path] = []
    for base_id in range(12):
        for aug_idx in range(3):
            synthetic_paths.append(Path(f"agrifresh_Tomato_aug_{aug_idx}_IMG_{base_id:03d}.jpg"))

    train_split, val_split, test_split = perform_stratified_split_on_class(synthetic_paths, random_seed_value=42)
    train_groups = {extract_image_group_id(p) for p in train_split}
    val_groups = {extract_image_group_id(p) for p in val_split}
    test_groups = {extract_image_group_id(p) for p in test_split}

    assert train_groups.isdisjoint(val_groups)
    assert train_groups.isdisjoint(test_groups)
    assert val_groups.isdisjoint(test_groups)


def test_soft_target_freshness_vector_balances_semifresh_and_preserves_probability_sum() -> None:
    """Memastikan soft-target SemiFresh membagi massa seimbang 50:50 antara Fresh_c dan Rotten_c."""
    semifresh_vec = build_soft_freshness_target_vector(
        number_of_classes=20,
        fresh_class_index=1,
        rotten_class_index=11,
        condition_stage="SemiFresh",
        label_smoothing=0.02,
    )
    assert float(np.sum(semifresh_vec)) == pytest.approx(1.0, abs=1e-6)
    assert float(semifresh_vec[1]) == pytest.approx(float(semifresh_vec[11]), abs=1e-6)
    assert float(semifresh_vec[1] + semifresh_vec[11]) > 0.95


def test_train_transform_and_custom_alpha_background_handle_transparent_png() -> None:
    """Memastikan penggantian latar transparan PNG & augmentasi train menghasilkan tensor [3, 224, 224] valid."""
    transparent_png = Image.new("RGBA", (180, 320), color=(200, 40, 40, 0))
    wood_rgb = (206, 178, 145)
    composited_pil = load_and_standardize_image(transparent_png, alpha_background_rgb=wood_rgb)
    assert composited_pil.mode == "RGB"
    assert composited_pil.getpixel((10, 10)) == wood_rgb

    train_pipeline = get_image_transform_pipeline("train")
    train_tensor: torch.Tensor = train_pipeline(composited_pil)
    assert tuple(train_tensor.shape) == (3, 224, 224)
    assert torch.isfinite(train_tensor).all()


def test_temperature_calibration_recenters_semifresh_median_and_sharpens_confidence() -> None:
    """Memastikan kalibrasi menggeser median SemiFresh (~0.82 -> ~0.50) dan mengangkat confidence yang teredam."""
    rng = np.random.default_rng(42)
    fresh_indices = np.arange(10, dtype=np.int64)
    rotten_indices = np.arange(10, 20, dtype=np.int64)

    # Simulasi logits validasi teredam (damped) di mana SemiFresh condong ke Fresh (+1.52 -> sigmoid ~0.82)
    val_logits_list: List[np.ndarray] = []
    val_labels_list: List[int] = []
    for comm_idx in range(10):
        for _ in range(8):
            z_fresh = rng.normal(-0.5, 0.15, size=20)
            z_fresh[comm_idx] = 2.6
            z_fresh[comm_idx + 10] = -2.2
            val_logits_list.append(z_fresh)
            val_labels_list.append(comm_idx)

            z_rotten = rng.normal(-0.5, 0.15, size=20)
            z_rotten[comm_idx] = -2.2
            z_rotten[comm_idx + 10] = 2.6
            val_logits_list.append(z_rotten)
            val_labels_list.append(comm_idx + 10)

    sf_logits_list: List[np.ndarray] = []
    sf_comm_list: List[int] = []
    for comm_idx in range(6):
        for _ in range(10):
            z_sf = rng.normal(-0.5, 0.15, size=20)
            z_sf[comm_idx] = 1.62
            z_sf[comm_idx + 10] = 0.10  # delta = +1.52 -> uncalibrated freshness = 0.8205!
            sf_logits_list.append(z_sf)
            sf_comm_list.append(comm_idx)

    cal_params = fit_vision_calibration_parameters_numpy(
        val_logits=np.asarray(val_logits_list, dtype=np.float32),
        val_labels=np.asarray(val_labels_list, dtype=np.int64),
        fresh_class_indices=fresh_indices,
        rotten_class_indices=rotten_indices,
        semi_fresh_val_logits=np.asarray(sf_logits_list, dtype=np.float32),
        semi_fresh_commodity_indices=np.asarray(sf_comm_list, dtype=np.int64),
    )

    # Uji langsung pada predictor inferensi dengan sampel SemiFresh Banana (indeks Fresh=1, Rotten=11)
    sample_sf_logits = np.full((1, 20), -0.5, dtype=np.float32)
    sample_sf_logits[0, 1] = 1.62
    sample_sf_logits[0, 11] = 0.10

    stub_onnx = MagicMock()
    stub_onnx.run.return_value = [sample_sf_logits]
    guarded_regressor = FoodSafetyGuardrailRegressor(estimator=_ConstantValueRegressorStub(3.0))

    uncalibrated_predictor = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=guarded_regressor,
        stub_onnx_session=stub_onnx,
    )
    calibrated_predictor = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=guarded_regressor,
        stub_onnx_session=stub_onnx,
    )
    calibrated_predictor._apply_calibration_dict(cal_params)

    jpeg_bytes = generate_in_memory_test_image_bytes(image_format="JPEG")
    raw_res = uncalibrated_predictor.predict_shelf_life_from_image_bytes(jpeg_bytes)
    cal_res = calibrated_predictor.predict_shelf_life_from_image_bytes(jpeg_bytes)

    assert raw_res["freshness_score"] > 0.80
    assert raw_res["ingredient_state"] == "Fresh"
    assert 0.35 <= cal_res["freshness_score"] <= 0.65
    assert cal_res["ingredient_state"] == "SemiFresh"
    assert cal_res["confidence"] > raw_res["confidence"]


# ==============================================================================
# 10. PENGUJIAN REGRESI LOCATION-ROUTED, FEATURE ENGINEERING, & PEMBULATAN #66
# ==============================================================================
class _PhysicsProportionalRegressorStub:
    """Stub deterministik monotonik berbasis q10_adjusted_base_days untuk uji unit Tahap 2."""

    def predict(self, input_features_dataframe: pd.DataFrame) -> np.ndarray:
        """Mengembalikan estimasi hari proporsional terhadap fitur fisika Q10."""
        engineered_dataframe: pd.DataFrame = engineer_shelflife_features(input_features_dataframe)
        return engineered_dataframe["q10_adjusted_base_days"].to_numpy(dtype=np.float64)


def test_engineer_shelflife_features_adds_expected_food_physics_columns() -> None:
    """Memastikan engineer_shelflife_features membentuk 7 fitur fisika Q10 & rem hewani secara akurat."""
    # --- Susun 3 Skenario Uji (Segar Ideal, Busuk dengan Alias 'room', & Daging Zona Bahaya) ---
    sample_input_dataframe: pd.DataFrame = pd.DataFrame(
        [
            {
                "commodity": "Chicken",
                "category": "Poultry",
                "storage_location": "chiller",
                "storage_temp": 4.0,
                "baseline_duration": 1.5,
                "freshness_score": 0.85,
            },
            {
                "commodity": "Tomato",
                "category": "Vegetable",
                "storage_location": "room",
                "storage_temp": 28.0,
                "baseline_duration": 3.0,
                "freshness_score": 0.20,
            },
            {
                "commodity": "Beef",
                "category": "Meat",
                "storage_location": "chiller",
                "storage_temp": 12.0,
                "baseline_duration": 4.0,
                "freshness_score": 0.90,
            },
        ]
    )

    engineered_result_dataframe: pd.DataFrame = engineer_shelflife_features(sample_input_dataframe)
    expected_engineered_columns: List[str] = [
        "effective_freshness",
        "expected_base_days",
        "is_rotten_flag",
        "temp_deviation",
        "is_animal_danger_zone",
        "q10_temperature_factor",
        "q10_adjusted_base_days",
    ]
    for column_name in expected_engineered_columns:
        assert column_name in engineered_result_dataframe.columns

    # Baris 0: Chicken segar di chiller ideal 4°C -> temp_deviation=0, factor=1.0, bukan danger zone
    assert float(engineered_result_dataframe.loc[0, "temp_deviation"]) == pytest.approx(0.0)
    assert float(engineered_result_dataframe.loc[0, "q10_temperature_factor"]) == pytest.approx(1.0)
    assert float(engineered_result_dataframe.loc[0, "is_rotten_flag"]) == 0.0
    assert float(engineered_result_dataframe.loc[0, "is_animal_danger_zone"]) == 0.0
    assert float(engineered_result_dataframe.loc[0, "q10_adjusted_base_days"]) > 0.0

    # Baris 1: Tomato busuk (<0.30) dengan lokasi 'room' (dinormalisasi ke pantry 28°C) -> 0.0 hari
    assert float(engineered_result_dataframe.loc[1, "temp_deviation"]) == pytest.approx(0.0)
    assert float(engineered_result_dataframe.loc[1, "effective_freshness"]) == 0.0
    assert float(engineered_result_dataframe.loc[1, "is_rotten_flag"]) == 1.0
    assert float(engineered_result_dataframe.loc[1, "q10_adjusted_base_days"]) == 0.0

    # Baris 2: Beef pada suhu kulkas rusak 12°C (>=10°C) -> zona bahaya hewani aktif, base days = 0.0
    assert float(engineered_result_dataframe.loc[2, "is_animal_danger_zone"]) == 1.0
    assert float(engineered_result_dataframe.loc[2, "q10_adjusted_base_days"]) == 0.0


def test_location_routed_shelf_life_regressor_routes_freezer_and_ambient_chilled() -> None:
    """Memastikan LocationRoutedShelfLifeRegressor memisahkan fit/predict antara freezer vs chiller/pantry."""
    from sklearn.dummy import DummyRegressor

    # --- Validasi Penolakan Saat Sub-Estimator Belum Diisi ---
    unconfigured_router = LocationRoutedShelfLifeRegressor()
    sample_routing_dataframe: pd.DataFrame = pd.DataFrame(
        [
            {"storage_location": "pantry", "baseline_duration": 3.0},
            {"storage_location": "room", "baseline_duration": 3.0},
            {"storage_location": "chiller", "baseline_duration": 6.0},
            {"storage_location": "freezer", "baseline_duration": 180.0},
            {"storage_location": "freezer", "baseline_duration": 220.0},
        ]
    )
    sample_target_days: np.ndarray = np.array([3.0, 3.0, 6.0, 180.0, 220.0], dtype=np.float64)

    with pytest.raises(ValueError):
        unconfigured_router.fit(sample_routing_dataframe, sample_target_days)
    with pytest.raises(ValueError):
        unconfigured_router.predict(sample_routing_dataframe)

    # --- Pelatihan & Verifikasi Pemisahan Rute Freezer (mean=200) vs Ambient/Chilled (mean=4) ---
    trained_router = LocationRoutedShelfLifeRegressor(
        ambient_chilled_estimator=DummyRegressor(strategy="mean"),
        freezer_estimator=DummyRegressor(strategy="mean"),
    )
    trained_router.fit(sample_routing_dataframe, sample_target_days)
    routed_predictions: np.ndarray = trained_router.predict(sample_routing_dataframe)

    assert routed_predictions.tolist() == pytest.approx([4.0, 4.0, 4.0, 200.0, 200.0])


def test_stage_two_rounding_bug_regression_chicken_chiller_and_zero_guardrails() -> None:
    """Test regresi tiket #66: Chicken segar chiller (0.9991) -> 1 hari, raw < 0.5 & guardrail -> 0 hari."""
    # --- 1. Kasus Bug #66: Chicken segar (0.85, chiller 4°C) dengan raw=0.9991 wajib menjadi 1 hari ---
    chicken_regressor = FoodSafetyGuardrailRegressor(
        estimator=_ConstantValueRegressorStub(0.9991)
    )
    chicken_predictor = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=chicken_regressor
    )
    chicken_recommendations: List[Dict[str, Any]] = (
        chicken_predictor.execute_stage_two_batch_shelf_life_estimation(
            detected_food="Chicken",
            freshness_score=0.85,
        )
    )
    chicken_days_by_location: Dict[str, int] = {
        item["storage_location"]: item["estimated_days_left"] for item in chicken_recommendations
    }
    assert chicken_days_by_location["chiller"] == 1
    assert chicken_days_by_location["pantry"] == 0  # baseline_duration = 0.0 -> guardrail tetap 0

    # --- 2. Kasus Raw < 0.5: Tidak boleh dipaksa max(1, ...), wajib dibulatkan ke 0 hari ---
    sub_half_regressor = FoodSafetyGuardrailRegressor(
        estimator=_ConstantValueRegressorStub(0.49)
    )
    sub_half_predictor = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=sub_half_regressor
    )
    sub_half_days, _ = sub_half_predictor.execute_stage_two_shelf_life_estimation(
        detected_food="Chicken",
        freshness_score=0.35,
        storage_location="chiller",
    )
    assert sub_half_days == 0

    # --- 3. Kasus Zero-Guardrail: Makanan busuk (<0.30) wajib 0 meski estimator mentah tinggi ---
    high_stub_predictor = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=FoodSafetyGuardrailRegressor(
            estimator=_ConstantValueRegressorStub(25.0)
        )
    )
    spoiled_recommendations: List[Dict[str, Any]] = (
        high_stub_predictor.execute_stage_two_batch_shelf_life_estimation(
            detected_food="Chicken",
            freshness_score=0.25,
        )
    )
    assert all(item["estimated_days_left"] == 0 for item in spoiled_recommendations)


def test_stage_two_monotonicity_and_integer_bounds() -> None:
    """Memastikan output Tahap 2 selalu int 0..3650 serta mematuhi monotonicity kesegaran & zona suhu."""
    physics_guarded_regressor = FoodSafetyGuardrailRegressor(
        estimator=_PhysicsProportionalRegressorStub()
    )
    predictor_instance = _create_lightweight_predictor_with_real_labels(
        stub_regressor_pipeline=physics_guarded_regressor
    )
    commodity_names: List[str] = list(
        predictor_instance.labels_configuration_dictionary["commodity_metadata"].keys()
    )
    descending_freshness_levels: List[float] = [0.95, 0.85, 0.60, 0.35, 0.20]

    for commodity_name in commodity_names:
        previous_days_by_zone: Dict[str, int] | None = None
        for freshness_level in descending_freshness_levels:
            zone_recommendations = predictor_instance.execute_stage_two_batch_shelf_life_estimation(
                detected_food=commodity_name,
                freshness_score=freshness_level,
            )
            current_days_by_zone: Dict[str, int] = {
                item["storage_location"]: item["estimated_days_left"]
                for item in zone_recommendations
            }

            # Validasi tipe int dan rentang 0..3650
            for predicted_days_int in current_days_by_zone.values():
                assert isinstance(predicted_days_int, int)
                assert 0 <= predicted_days_int <= MAXIMUM_ESTIMATED_SHELF_LIFE_DAYS

            # Validasi monotonicity kesegaran: freshness lebih rendah tidak boleh menghasilkan hari lebih panjang
            if previous_days_by_zone is not None:
                for zone_key, current_days_int in current_days_by_zone.items():
                    assert current_days_int <= previous_days_by_zone[zone_key]
            previous_days_by_zone = current_days_by_zone

            # Validasi monotonicity suhu pada kondisi segar (kecuali Potato & Cucumber)
            if freshness_level == 0.85:
                if commodity_name == "Banana":
                    # Pengecualian zona sesuai aturan QA: pantry (3,5 hari) lebih lama dari chiller (3 hari)
                    # karena suhu dingin menyebabkan chilling injury pada kulit pisang.
                    assert current_days_by_zone["freezer"] >= current_days_by_zone["pantry"]
                elif commodity_name == "Potato":
                    assert current_days_by_zone["freezer"] >= current_days_by_zone["pantry"]
                elif commodity_name == "Cucumber":
                    assert current_days_by_zone["freezer"] == 0
                    assert current_days_by_zone["chiller"] >= current_days_by_zone["pantry"]
                else:
                    assert (
                        current_days_by_zone["freezer"]
                        >= current_days_by_zone["chiller"]
                        >= current_days_by_zone["pantry"]
                    )

