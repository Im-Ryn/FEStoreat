"""Modul evaluasi model MobileNetV3-Small, perhitungan Freshness Score, dan visualisasi Grad-CAM.

Alur besar file ini:
1. Memuat model terlatih dari file checkpoint (.pt) menggunakan arsitektur dari train.py.
2. Menghitung Freshness Score (0.0 - 1.0) dengan membandingkan peluang Fresh vs Rotten.
3. Mengevaluasi model pada sekumpulan foto (DataLoader) atau 1 foto tunggal (+ ukur kecepatan ms).
4. Membuat peta panas Grad-CAM agar kita bisa melihat bagian foto mana yang diperhatikan AI.
"""

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader

from ml.src.preprocess import (
    get_image_transform_pipeline,
    load_and_standardize_image,
)
from ml.src.train import build_mobilenet_v3_classifier

# Ambang batas tunggal status busuk (Rotten), seragam dengan API Contract v1.0.0 & inference.py
ROTTEN_SPOILAGE_THRESHOLD: float = 0.30


def load_trained_mobilenet_checkpoint(
    checkpoint_file_path: Union[Path, str],
    hardware_computing_device: torch.device = torch.device("cpu"),
) -> Tuple[nn.Module, Dict[str, Any]]:
    """Memuat bobot model MobileNetV3-Small yang sudah dilatih dari file checkpoint (.pt).

    Args:
        checkpoint_file_path: Path menuju file checkpoint (.pt).
        hardware_computing_device: Perangkat tujuan (CUDA, MPS, atau CPU).

    Returns:
        Tuple berisi (model_siap_evaluasi, metadata_checkpoint_dictionary).
    """
    checkpoint_path: Path = Path(checkpoint_file_path)
    if not checkpoint_path.exists():
        raise FileNotFoundError(f"Berkas checkpoint tidak ditemukan: {checkpoint_path}")

    # --- 1. Baca File Checkpoint ke Perangkat Tujuan ---
    payload: Any = torch.load(checkpoint_path, map_location=hardware_computing_device)
    is_dict_payload: bool = isinstance(payload, dict)

    target_classes_count: int = (
        payload.get("hyperparameters", {}).get("number_of_target_classes", 20)
        if is_dict_payload
        else 20
    )
    model_weights: Dict[str, Any] = (
        payload["model_state_dict"]
        if (is_dict_payload and "model_state_dict" in payload)
        else payload
    )

    # --- 2. Bangun Kerangka Model Sesuai Arsitektur Checkpoint lalu Pasang Bobot Terlatih ---
    arch_label: str = (
        str(payload.get("model_architecture", "MobileNetV3-Small"))
        if is_dict_payload
        else "MobileNetV3-Small"
    )
    backbone_hint: str = (
        str(payload.get("hyperparameters", {}).get("backbone_name", arch_label))
        if is_dict_payload
        else arch_label
    )
    mobilenet_model: nn.Module = build_mobilenet_v3_classifier(
        number_of_target_classes=target_classes_count,
        hardware_device=hardware_computing_device,
        use_pretrained_weights=False,
        architecture_name=backbone_hint,
    )
    mobilenet_model.load_state_dict(model_weights)
    mobilenet_model.eval()  # Wajib mode eval() saat prediksi/evaluasi

    default_calibration = {
        "logit_temperature": 1.0,
        "freshness_temperature": 1.0,
        "freshness_logit_bias": 0.0,
    }
    metadata: Dict[str, Any] = {
        "model_architecture": arch_label,
        "epoch": payload.get("epoch", "N/A") if is_dict_payload else "N/A",
        "best_validation_accuracy": payload.get("best_validation_accuracy") if is_dict_payload else None,
        "best_validation_macro_f1": payload.get("best_validation_macro_f1") if is_dict_payload else None,
        "best_validation_loss": payload.get("best_validation_loss") if is_dict_payload else None,
        "calibration": payload.get("calibration", default_calibration) if is_dict_payload else default_calibration,
    }
    return mobilenet_model, metadata


def apply_calibration_to_logits_numpy(
    raw_logits_1d: np.ndarray,
    calibration_parameters: Optional[Dict[str, float]] = None,
) -> np.ndarray:
    """Menghitung probabilitas softmax terkalibrasi dari vektor logits mentah [20]."""
    logit_temp: float = (
        max(0.1, float(calibration_parameters.get("logit_temperature", 1.0)))
        if calibration_parameters
        else 1.0
    )
    scaled_logits: np.ndarray = raw_logits_1d.astype(np.float64) / logit_temp
    shifted: np.ndarray = scaled_logits - np.max(scaled_logits)
    exp_vals: np.ndarray = np.exp(shifted)
    return (exp_vals / np.sum(exp_vals)).astype(np.float32)


def compute_commodity_and_freshness_score(
    class_probabilities_tensor: torch.Tensor,
    labels_configuration_dictionary: Dict[str, Any],
    raw_logits_tensor: Optional[torch.Tensor] = None,
    calibration_parameters: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Mengubah 20 probabilitas/logits kelas menjadi nama makanan, keyakinan, dan Freshness Score (0.0 - 1.0)."""
    logits_np: Optional[np.ndarray] = (
        raw_logits_tensor.detach().cpu().numpy().astype(np.float64)
        if raw_logits_tensor is not None
        else None
    )
    if logits_np is not None and calibration_parameters is not None:
        probabilities: np.ndarray = apply_calibration_to_logits_numpy(logits_np, calibration_parameters)
    else:
        probabilities = class_probabilities_tensor.detach().cpu().numpy()

    commodity_metadata: Dict[str, Any] = labels_configuration_dictionary.get("commodity_metadata", {})
    idx_to_class: Dict[str, str] = labels_configuration_dictionary.get("idx_to_class", {})

    # --- 1. Cari Makanan dengan Total Peluang (Fresh + Rotten) Tertinggi ---
    best_commodity_name: str = ""
    best_commodity_index: int = 0
    best_total_prob: float = -1.0
    best_fresh_prob: float = 0.0
    best_fresh_class_idx: int = 0
    best_rotten_class_idx: int = 0

    for local_index, commodity_name in enumerate(sorted(commodity_metadata.keys())):
        info: Dict[str, Any] = commodity_metadata[commodity_name]
        f_idx: int = int(info["fresh_class_idx"])
        r_idx: int = int(info["rotten_class_idx"])
        fresh_prob: float = float(probabilities[f_idx])
        rotten_prob: float = float(probabilities[r_idx])
        total_prob: float = fresh_prob + rotten_prob

        if total_prob > best_total_prob:
            best_total_prob = total_prob
            best_fresh_prob = fresh_prob
            best_commodity_name = commodity_name
            best_commodity_index = local_index
            best_fresh_class_idx = f_idx
            best_rotten_class_idx = r_idx

    # --- 2. Hitung Freshness Score (0.0 - 1.0) dengan Dukungan Kalibrasi Temperatur ---
    fresh_temp: float = (
        max(0.1, float(calibration_parameters.get("freshness_temperature", 1.0)))
        if calibration_parameters
        else 1.0
    )
    fresh_bias: float = (
        float(calibration_parameters.get("freshness_logit_bias", 0.0))
        if calibration_parameters
        else 0.0
    )
    if logits_np is not None and (abs(fresh_temp - 1.0) > 1e-6 or abs(fresh_bias) > 1e-6):
        delta_z: float = (
            float(logits_np[best_fresh_class_idx] - logits_np[best_rotten_class_idx]) + fresh_bias
        ) / fresh_temp
        freshness_score = float(1.0 / (1.0 + np.exp(-np.clip(delta_z, -30.0, 30.0))))
    else:
        freshness_score = best_fresh_prob / best_total_prob if best_total_prob > 1e-7 else 0.5

    # --- 3. Kelompokkan ke 3 Zona Kesegaran (Seragam dengan Threshold Busuk < 0.30) ---
    if freshness_score >= 0.70:
        condition_status: str = "Fresh"
    elif freshness_score >= ROTTEN_SPOILAGE_THRESHOLD:
        condition_status = "SemiFresh"
    else:
        condition_status = "Rotten"

    global_top_index: int = int(np.argmax(probabilities))
    return {
        "detected_commodity": best_commodity_name,
        "commodity_confidence": round(best_total_prob, 4),
        "detected_condition": condition_status,
        "freshness_score": round(freshness_score, 4),
        "commodity_index": best_commodity_index,
        "overall_predicted_class_index": global_top_index,
        "raw_predicted_class_name": idx_to_class.get(str(global_top_index), "Unknown"),
    }


def evaluate_model_on_dataloader(
    neural_network_model: nn.Module,
    evaluation_data_loader: DataLoader,
    hardware_device: torch.device,
    labels_configuration_dictionary: Dict[str, Any],
    max_evaluation_batches: Optional[int] = None,
    calibration_parameters: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Menjalankan prediksi massal pada DataLoader uji dan mengumpulkan semua metrik dasarnya."""
    neural_network_model.eval()
    ground_truth_list: List[int] = []
    predicted_list: List[int] = []
    confidences_list: List[float] = []
    freshness_list: List[float] = []
    probabilities_list: List[np.ndarray] = []

    logit_temp: float = (
        max(0.1, float(calibration_parameters.get("logit_temperature", 1.0)))
        if calibration_parameters
        else 1.0
    )

    with torch.no_grad():
        for batch_index, (images_batch, labels_batch) in enumerate(evaluation_data_loader):
            if max_evaluation_batches is not None and batch_index >= max_evaluation_batches:
                break

            logits_batch: torch.Tensor = neural_network_model(images_batch.to(hardware_device))
            probs_batch: torch.Tensor = torch.softmax(logits_batch / logit_temp, dim=1)

            for sample_index in range(images_batch.size(0)):
                single_probs: torch.Tensor = probs_batch[sample_index]
                score_result: Dict[str, Any] = compute_commodity_and_freshness_score(
                    class_probabilities_tensor=single_probs,
                    labels_configuration_dictionary=labels_configuration_dictionary,
                    raw_logits_tensor=logits_batch[sample_index],
                    calibration_parameters=calibration_parameters,
                )
                ground_truth_list.append(int(labels_batch[sample_index].item()))
                predicted_list.append(int(score_result["overall_predicted_class_index"]))
                confidences_list.append(float(score_result["commodity_confidence"]))
                freshness_list.append(float(score_result["freshness_score"]))
                probabilities_list.append(single_probs.cpu().numpy())

    return {
        "ground_truth_indices": np.array(ground_truth_list),
        "predicted_indices": np.array(predicted_list),
        "commodity_confidences": np.array(confidences_list),
        "freshness_scores": np.array(freshness_list),
        "all_softmax_probabilities": np.array(probabilities_list),
    }


def predict_single_image_freshness(
    image_input: Union[Path, str, bytes, Image.Image],
    evaluation_model: nn.Module,
    hardware_computing_device: torch.device,
    labels_configuration_dictionary: Dict[str, Any],
    calibration_parameters: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Memprediksi 1 foto makanan lengkap dengan skor kesegaran, estimasi hari dasar, dan kecepatan (ms)."""
    rgb_image: Image.Image = load_and_standardize_image(image_input)
    inference_pipeline = get_image_transform_pipeline("inference")
    batched_tensor: torch.Tensor = inference_pipeline(rgb_image).unsqueeze(0).to(hardware_computing_device)

    logit_temp: float = (
        max(0.1, float(calibration_parameters.get("logit_temperature", 1.0)))
        if calibration_parameters
        else 1.0
    )

    evaluation_model.eval()
    start_time: float = time.perf_counter()
    with torch.no_grad():
        logits: torch.Tensor = evaluation_model(batched_tensor).squeeze(0)
        probabilities: torch.Tensor = torch.softmax(logits / logit_temp, dim=0)
    latency_ms: float = (time.perf_counter() - start_time) * 1000.0

    score_result: Dict[str, Any] = compute_commodity_and_freshness_score(
        class_probabilities_tensor=probabilities,
        labels_configuration_dictionary=labels_configuration_dictionary,
        raw_logits_tensor=logits,
        calibration_parameters=calibration_parameters,
    )
    commodity_name: str = str(score_result["detected_commodity"])
    freshness_score: float = float(score_result["freshness_score"])

    commodity_info: Dict[str, Any] = labels_configuration_dictionary.get("commodity_metadata", {}).get(
        commodity_name, {}
    )
    pantry_storage_rules: Dict[str, Any] = commodity_info.get("storage_rules", {}).get("pantry", {})
    baseline_days: float = float(pantry_storage_rules.get("baseline_mid_days", 5.0))
    estimated_days_left: int = max(0, int(round(baseline_days * (freshness_score**1.2))))

    return {
        "standardized_image": rgb_image,
        "detected_commodity": commodity_name,
        "detected_condition": str(score_result["detected_condition"]),
        "commodity_confidence": float(score_result["commodity_confidence"]),
        "freshness_score": freshness_score,
        "estimated_days_left": estimated_days_left,
        "latency_ms": round(latency_ms, 2),
        "raw_predicted_class_name": str(score_result["raw_predicted_class_name"]),
        "overall_predicted_class_index": int(score_result["overall_predicted_class_index"]),
    }


class MobileNetV3GradCAM:
    """Visualisasi Grad-CAM (peta panas) untuk melihat bagian foto mana yang paling dilihat AI.

    Cara kerja singkat:
    1. Saat foto masuk (forward), kita "intip" peta fitur dari layer konvolusi terakhir.
    2. Saat skor kelas dihitung balik (backward), kita "intip" seberapa penting tiap fitur itu.
    3. Gabungan keduanya menghasilkan peta panas 224x224 yang bisa ditempel ke foto asli.
    """

    def __init__(
        self,
        neural_network_model: nn.Module,
        target_layer_module: Optional[nn.Module] = None,
    ) -> None:
        """Memasang penyadap (hook) pada layer konvolusi target untuk menangkap aktivasi & gradien.

        Args:
            neural_network_model: Model MobileNetV3-Small.
            target_layer_module: Layer konvolusi yang diamati (default: layer fitur terakhir).
        """
        self.neural_network_model: nn.Module = neural_network_model
        self.neural_network_model.eval()
        self.target_layer_module: nn.Module = (
            self.neural_network_model.features[-1] if target_layer_module is None else target_layer_module
        )
        self.extracted_gradients: Optional[torch.Tensor] = None
        self.extracted_activations: Optional[torch.Tensor] = None
        self._register_forward_backward_hooks()

    def _register_forward_backward_hooks(self) -> None:
        """Memasang forward hook (tangkap fitur) dan backward hook (tangkap gradien)."""

        def forward_hook_callback(
            module: nn.Module, input_tensor: Tuple[torch.Tensor, ...], output_tensor: torch.Tensor
        ) -> None:
            self.extracted_activations = output_tensor.detach()

        def backward_hook_callback(
            module: nn.Module,
            grad_input_tensor: Tuple[torch.Tensor, ...],
            grad_output_tensor: Tuple[torch.Tensor, ...],
        ) -> None:
            self.extracted_gradients = grad_output_tensor[0].detach()

        self.target_layer_module.register_forward_hook(forward_hook_callback)
        self.target_layer_module.register_full_backward_hook(backward_hook_callback)

    def generate_gradcam_heatmap(
        self,
        input_image_tensor: torch.Tensor,
        target_class_index: int,
    ) -> np.ndarray:
        """Menghasilkan peta panas Grad-CAM 2D [224, 224] dengan nilai 0.0 (dingin) sampai 1.0 (panas).

        Args:
            input_image_tensor: Tensor foto berukuran [1, 3, 224, 224] atau [3, 224, 224].
            target_class_index: Indeks kelas (0..19) yang ingin kita lihat alasannya.

        Returns:
            Array NumPy 2D berukuran [224, 224] bernilai [0.0, 1.0].
        """
        if input_image_tensor.dim() == 3:
            input_image_tensor = input_image_tensor.unsqueeze(0)

        # --- 1. Jalankan Forward lalu Backward pada Skor Kelas Target ---
        output_logits: torch.Tensor = self.neural_network_model(input_image_tensor)
        self.neural_network_model.zero_grad()
        output_logits[0, target_class_index].backward(retain_graph=True)

        # --- 2. Gabungkan Peta Fitur & Bobot Gradiennya ---
        # Rata-ratakan gradien per channel, kalikan dengan aktivasi, lalu ambil nilai positif (ReLU)
        pooled_gradients: torch.Tensor = torch.mean(self.extracted_gradients, dim=[2, 3], keepdim=True)
        weighted_map: torch.Tensor = torch.relu(
            torch.sum(pooled_gradients * self.extracted_activations, dim=1, keepdim=True)
        )

        # --- 3. Normalisasi ke [0..1] dan Perbesar Kembali ke Ukuran Foto 224x224 ---
        max_value: float = float(weighted_map.max().item())
        normalized_map: torch.Tensor = weighted_map / max_value if max_value > 1e-7 else weighted_map
        upsampled_map: torch.Tensor = nn.functional.interpolate(
            normalized_map, size=(224, 224), mode="bilinear", align_corners=False
        )
        return upsampled_map.squeeze().cpu().numpy()

    def overlay_heatmap_on_image(
        self,
        standardized_pil_image: Image.Image,
        gradcam_heatmap_numpy: np.ndarray,
        overlay_alpha_blending_ratio: float = 0.50,
        colormap_style_name: str = "jet",
    ) -> np.ndarray:
        """Menempelkan peta panas berwarna di atas foto asli agar mudah dilihat manusia.

        Args:
            standardized_pil_image: Foto asli berformat PIL.Image.
            gradcam_heatmap_numpy: Peta panas 2D [224, 224] bernilai [0.0, 1.0].
            overlay_alpha_blending_ratio: Tingkat transparansi warna heatmap (default: 0.50).
            colormap_style_name: Skema warna matplotlib (default: 'jet', biru=rendah, merah=tinggi).

        Returns:
            Array gambar RGB uint8 [224, 224, 3] siap ditampilkan di matplotlib.
        """
        import matplotlib.pyplot as plt

        resized_photo: np.ndarray = np.array(standardized_pil_image.resize((224, 224)), dtype=np.float32) / 255.0
        colored_heatmap: np.ndarray = plt.get_cmap(colormap_style_name)(gradcam_heatmap_numpy)[:, :, :3]

        blended_image: np.ndarray = (
            (1.0 - overlay_alpha_blending_ratio) * resized_photo
            + overlay_alpha_blending_ratio * colored_heatmap
        )
        return (np.clip(blended_image, 0.0, 1.0) * 255.0).astype(np.uint8)
