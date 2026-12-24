"""Skrip pelatihan model klasifikasi foto makanan MobileNetV3-Small (20 kelas).

Alur besar file ini:
1. Mengunci angka acak (seed) & memilih perangkat terbaik (GPU CUDA / MPS / CPU).
2. Memuat model MobileNetV3-Small bawaan ImageNet lalu mengganti layer terakhir jadi 20 kelas.
3. Menjalankan latihan per epoch: Model menebak -> hitung kesalahan (loss) -> perbaiki bobot.
4. Menyimpan model terbaik (.pt) dan berhenti otomatis (Early Stopping) jika akurasi stagnan.
"""

import argparse
import copy
import json
import os
import random
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
import torch.optim as optim
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader
from torchvision import models
try:
    from tqdm import tqdm
except ImportError:
    def tqdm(iterable: Any, **_kwargs: Any) -> Any:  # type: ignore[misc]
        """Fallback ringan jika tqdm tidak dipasang (mis. di container serve atau CI)."""
        return iterable

from ml.src.preprocess import create_data_loaders

# --- Konstanta Hyperparameter Optimal (Sweet Spot) ---
DEFAULT_REPRODUCIBILITY_SEED: int = 42
DEFAULT_TRAINING_BATCH_SIZE: int = 32
DEFAULT_INITIAL_LEARNING_RATE: float = 2e-4
DEFAULT_BACKBONE_LR_FACTOR: float = 0.25
DEFAULT_MINIMUM_LEARNING_RATE_COSINE: float = 1e-5
DEFAULT_WEIGHT_DECAY_COEFFICIENT: float = 1e-4
DEFAULT_MAXIMUM_EPOCHS_COUNT: int = 25
DEFAULT_EARLY_STOPPING_PATIENCE: int = 6
DEFAULT_LABEL_SMOOTHING: float = 0.02
DEFAULT_NUMBER_OF_TARGET_CLASSES: int = 20
DEFAULT_MODEL_ARCHITECTURE: str = "mobilenet_v3_small"
DEFAULT_CHECKPOINT_FILENAME: str = "mobilenetv3_best_collab.pt"
DEFAULT_CALIBRATION_FILENAME: str = "vision_calibration.json"


def enforce_reproducibility_seed(random_seed_value: int = DEFAULT_REPRODUCIBILITY_SEED) -> None:
    """Mengunci seluruh generator angka acak agar hasil latihan bisa diulang dengan hasil sama.

    Args:
        random_seed_value: Angka kunci pengacak (default: 42).
    """
    random.seed(random_seed_value)
    np.random.seed(random_seed_value)
    torch.manual_seed(random_seed_value)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(random_seed_value)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def detect_optimal_hardware_computing_device() -> torch.device:
    """Memilih perangkat komputasi tercepat yang tersedia: GPU NVIDIA (CUDA), Apple (MPS), atau CPU.

    Returns:
        Objek torch.device yang akan digunakan untuk melatih model.
    """
    if torch.cuda.is_available():
        device = torch.device("cuda")
        gpu_name: str = torch.cuda.get_device_name(0)
        vram_gb: float = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        print(f"Perangkat Komputasi Aktif : CUDA GPU ({gpu_name}) - {vram_gb:.2f} GB")
        return device

    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        print("Perangkat Komputasi Aktif : Apple Silicon GPU (MPS)")
        return torch.device("mps")

    print("Perangkat Komputasi Aktif : CPU Standar")
    return torch.device("cpu")


def build_mobilenet_v3_classifier(
    number_of_target_classes: int = DEFAULT_NUMBER_OF_TARGET_CLASSES,
    hardware_device: torch.device = torch.device("cpu"),
    use_pretrained_weights: bool = True,
    architecture_name: str = DEFAULT_MODEL_ARCHITECTURE,
) -> nn.Module:
    """Membangun model MobileNetV3 (Small atau Large) dan mengganti output akhirnya menjadi 20 kelas.

    Mendukung 'mobilenet_v3_small' (sangat ringan) dan 'mobilenet_v3_large' (ekstraksi tekstur daging/buah
    lebih kuat namun tetap < 25 MB & < 15 ms di ONNX Runtime CPU).
    """
    normalized_arch: str = architecture_name.strip().lower()
    if "large" in normalized_arch:
        pretrained_weights = models.MobileNet_V3_Large_Weights.DEFAULT if use_pretrained_weights else None
        mobilenet_model: nn.Module = models.mobilenet_v3_large(weights=pretrained_weights)
    else:
        pretrained_weights = models.MobileNet_V3_Small_Weights.DEFAULT if use_pretrained_weights else None
        mobilenet_model = models.mobilenet_v3_small(weights=pretrained_weights)

    input_features_count: int = mobilenet_model.classifier[3].in_features
    mobilenet_model.classifier[3] = nn.Linear(
        in_features=input_features_count,
        out_features=number_of_target_classes,
        bias=True,
    )
    return mobilenet_model.to(hardware_device)


def build_mobilenet_v3_small_classifier(
    number_of_target_classes: int = DEFAULT_NUMBER_OF_TARGET_CLASSES,
    hardware_device: torch.device = torch.device("cpu"),
    use_pretrained_weights: bool = True,
) -> nn.Module:
    """Alias kompatibilitas mundur untuk membangun MobileNetV3-Small 20 kelas."""
    return build_mobilenet_v3_classifier(
        number_of_target_classes=number_of_target_classes,
        hardware_device=hardware_device,
        use_pretrained_weights=use_pretrained_weights,
        architecture_name="mobilenet_v3_small",
    )


def build_differential_adamw_optimizer(
    mobilenet_model: nn.Module,
    head_learning_rate: float = DEFAULT_INITIAL_LEARNING_RATE,
    backbone_lr_factor: float = DEFAULT_BACKBONE_LR_FACTOR,
    weight_decay: float = DEFAULT_WEIGHT_DECAY_COEFFICIENT,
) -> optim.AdamW:
    """Membuat AdamW dengan laju belajar bertingkat agar fitur dasar ImageNet tidak terhapus (catastrophic forgetting).

    Layer konvolusi awal/menengah diberi LR lebih kecil (0.25x) agar kemampuan mengenali tepi & objek
    dunia nyata terjaga, sedangkan blok konvolusi akhir & classifier head diberi LR penuh.
    """
    early_backbone_modules = list(mobilenet_model.features[:-3])
    deep_and_head_modules = [mobilenet_model.features[-3:], mobilenet_model.classifier]

    early_params = [p for mod in early_backbone_modules for p in mod.parameters() if p.requires_grad]
    deep_params = [p for mod in deep_and_head_modules for p in mod.parameters() if p.requires_grad]

    return optim.AdamW(
        [
            {"params": early_params, "lr": head_learning_rate * backbone_lr_factor},
            {"params": deep_params, "lr": head_learning_rate},
        ],
        lr=head_learning_rate,
        weight_decay=weight_decay,
    )


def compute_flexible_cross_entropy_loss(
    logits_batch: torch.Tensor,
    targets_batch: torch.Tensor,
    label_smoothing: float = DEFAULT_LABEL_SMOOTHING,
) -> torch.Tensor:
    """Menghitung Cross-Entropy baik untuk label integer 1D maupun soft-target probabilitas 2D [B, C]."""
    if targets_batch.dim() == 2 and targets_batch.is_floating_point():
        log_probabilities: torch.Tensor = F.log_softmax(logits_batch, dim=1)
        return -(targets_batch * log_probabilities).sum(dim=1).mean()
    return F.cross_entropy(logits_batch, targets_batch.long(), label_smoothing=label_smoothing)


def compute_macro_f1_score_numpy(
    true_indices: np.ndarray,
    predicted_indices: np.ndarray,
    number_of_classes: int = DEFAULT_NUMBER_OF_TARGET_CLASSES,
) -> float:
    """Menghitung Macro-F1 murni dengan NumPy agar kelas kecil (Beef, Chicken, Mango) ikut menentukan model terbaik."""
    f1_per_class: List[float] = []
    for class_idx in range(number_of_classes):
        tp = float(np.sum((true_indices == class_idx) & (predicted_indices == class_idx)))
        fp = float(np.sum((true_indices != class_idx) & (predicted_indices == class_idx)))
        fn = float(np.sum((true_indices == class_idx) & (predicted_indices != class_idx)))
        denom = (2.0 * tp) + fp + fn
        if (tp + fn) > 0:
            f1_per_class.append((2.0 * tp) / denom if denom > 0 else 0.0)
    return float(np.mean(f1_per_class)) if f1_per_class else 0.0


def fit_vision_calibration_parameters_numpy(
    val_logits: np.ndarray,
    val_labels: np.ndarray,
    fresh_class_indices: np.ndarray,
    rotten_class_indices: np.ndarray,
    semi_fresh_val_logits: Optional[np.ndarray] = None,
    semi_fresh_commodity_indices: Optional[np.ndarray] = None,
) -> Dict[str, float]:
    """Mengkalibrasi temperatur confidence (NLL 20-kelas) dan kurva freshness_score (Brier Fresh/SemiFresh/Rotten).

    1. logit_temperature (T_cls): mengoptimalkan ketajaman confidence komoditas pada data validasi.
    2. freshness_temperature (T_fresh) & freshness_logit_bias (b_fresh): menyeimbangkan kurva
       sigmoid((z_fresh - z_rotten + b_fresh) / T_fresh) agar Fresh -> ~1.0, SemiFresh -> ~0.50, Rotten -> ~0.0.
    """
    # --- 1. Cari logit_temperature Terbaik (Minimasi Negative Log-Likelihood Validasi) ---
    best_logit_temp: float = 1.0
    best_nll: float = float("inf")
    row_indices = np.arange(len(val_labels))

    for candidate_t in np.linspace(0.45, 2.50, 83):
        scaled = val_logits / candidate_t
        scaled = scaled - np.max(scaled, axis=1, keepdims=True)
        log_probs = scaled - np.log(np.sum(np.exp(scaled), axis=1, keepdims=True))
        nll_val = float(-np.mean(log_probs[row_indices, val_labels]))
        if nll_val < best_nll:
            best_nll = nll_val
            best_logit_temp = float(candidate_t)

    # --- 2. Kumpulkan Selisih Logit (z_fresh - z_rotten) pada Komoditas Asli ---
    num_commodities: int = len(fresh_class_indices)
    val_commodities = val_labels % num_commodities
    val_is_fresh = (val_labels < num_commodities).astype(np.float64)

    val_fresh_z = val_logits[row_indices, fresh_class_indices[val_commodities]]
    val_rotten_z = val_logits[row_indices, rotten_class_indices[val_commodities]]
    val_delta_z = val_fresh_z - val_rotten_z

    has_semi_fresh: bool = (
        semi_fresh_val_logits is not None
        and semi_fresh_commodity_indices is not None
        and len(semi_fresh_val_logits) > 0
    )

    if has_semi_fresh:
        sf_rows = np.arange(len(semi_fresh_val_logits))
        sf_fresh_z = semi_fresh_val_logits[sf_rows, fresh_class_indices[semi_fresh_commodity_indices]]
        sf_rotten_z = semi_fresh_val_logits[sf_rows, rotten_class_indices[semi_fresh_commodity_indices]]
        sf_delta_z = sf_fresh_z - sf_rotten_z
        bias_grid = np.linspace(-2.50, 2.50, 101)
    else:
        sf_delta_z = np.empty(0, dtype=np.float64)
        bias_grid = np.array([0.0], dtype=np.float64)

    fresh_mask = val_is_fresh > 0.5
    rotten_mask = ~fresh_mask

    best_fresh_temp: float = 1.0
    best_fresh_bias: float = 0.0
    best_brier_objective: float = float("inf")

    for candidate_tf in np.linspace(0.60, 3.80, 65):
        for candidate_bias in bias_grid:
            val_scores = 1.0 / (1.0 + np.exp(-np.clip((val_delta_z + candidate_bias) / candidate_tf, -30.0, 30.0)))
            fresh_mse = float(np.mean((val_scores[fresh_mask] - 1.0) ** 2)) if np.any(fresh_mask) else 0.0
            rotten_mse = float(np.mean((val_scores[rotten_mask] - 0.0) ** 2)) if np.any(rotten_mask) else 0.0

            if has_semi_fresh:
                sf_scores = 1.0 / (1.0 + np.exp(-np.clip((sf_delta_z + candidate_bias) / candidate_tf, -30.0, 30.0)))
                sf_mse = float(np.mean((sf_scores - 0.50) ** 2))
                sf_median_penalty = float((np.median(sf_scores) - 0.50) ** 2)
                objective = (fresh_mse + rotten_mse + 1.25 * sf_mse) / 3.25 + 0.50 * sf_median_penalty
            else:
                objective = 0.5 * (fresh_mse + rotten_mse)

            if objective < best_brier_objective:
                best_brier_objective = objective
                best_fresh_temp = float(candidate_tf)
                best_fresh_bias = float(candidate_bias)

    return {
        "logit_temperature": round(best_logit_temp, 4),
        "freshness_temperature": round(best_fresh_temp, 4),
        "freshness_logit_bias": round(best_fresh_bias, 4),
    }


class EarlyStoppingMonitor:
    """Menghentikan latihan lebih awal jika akurasi validasi tidak naik-naik selama beberapa epoch."""

    def __init__(
        self,
        patience_epochs_count: int = DEFAULT_EARLY_STOPPING_PATIENCE,
        minimum_improvement_delta: float = 0.001,
    ) -> None:
        """Inisialisasi batas kesabaran (patience) dan kenaikan minimum yang dianggap membaik.

        Args:
            patience_epochs_count: Berapa epoch berturut-turut boleh stagnan sebelum berhenti.
            minimum_improvement_delta: Kenaikan akurasi minimum agar dianggap rekor baru.
        """
        self.patience_epochs_count: int = patience_epochs_count
        self.minimum_improvement_delta: float = minimum_improvement_delta
        self.consecutive_stagnant_epochs_counter: int = 0
        self.best_observed_metric_value: float = -float("inf")
        self.is_early_stopping_triggered: bool = False

    def evaluate_epoch_progress(self, current_validation_accuracy: float) -> bool:
        """Mengecek apakah akurasi epoch ini memecahkan rekor sebelumnya.

        Args:
            current_validation_accuracy: Akurasi validasi epoch yang baru selesai.

        Returns:
            True jika ada perbaikan signifikan, False jika stagnan.
        """
        if current_validation_accuracy > self.best_observed_metric_value + self.minimum_improvement_delta:
            self.best_observed_metric_value = current_validation_accuracy
            self.consecutive_stagnant_epochs_counter = 0
            return True

        self.consecutive_stagnant_epochs_counter += 1
        if self.consecutive_stagnant_epochs_counter >= self.patience_epochs_count:
            self.is_early_stopping_triggered = True
        return False


def _run_train_epoch(
    neural_network_model: nn.Module,
    training_data_loader: DataLoader,
    loss_criterion: Optional[nn.Module],
    optimizer_instance: optim.Optimizer,
    hardware_device: torch.device,
    epoch_label: str,
    label_smoothing: float = DEFAULT_LABEL_SMOOTHING,
) -> Tuple[float, float]:
    """Menjalankan 1 putaran latihan (train) penuh, mendukung hard label 1D maupun soft-target 2D."""
    neural_network_model.train()
    total_loss: float = 0.0
    total_correct: int = 0
    total_samples: int = 0

    progress_bar = tqdm(training_data_loader, desc=epoch_label, leave=False)
    for images_batch, labels_batch in progress_bar:
        images_batch = images_batch.to(hardware_device, non_blocking=True)
        labels_batch = labels_batch.to(hardware_device, non_blocking=True)
        batch_size: int = images_batch.size(0)

        # === 5 LANGKAH INTI TRAINING PYTORCH ===
        optimizer_instance.zero_grad()
        logits_batch: torch.Tensor = neural_network_model(images_batch)
        if labels_batch.dim() == 2 and labels_batch.is_floating_point():
            batch_loss = compute_flexible_cross_entropy_loss(
                logits_batch, labels_batch, label_smoothing=label_smoothing
            )
        elif loss_criterion is not None:
            batch_loss = loss_criterion(logits_batch, labels_batch)
        else:
            batch_loss = compute_flexible_cross_entropy_loss(
                logits_batch, labels_batch, label_smoothing=label_smoothing
            )
        batch_loss.backward()
        optimizer_instance.step()

        total_loss += batch_loss.item() * batch_size
        predicted_classes: torch.Tensor = logits_batch.argmax(dim=1)
        if labels_batch.dim() == 2 and labels_batch.is_floating_point():
            # Untuk soft-target: benar jika kelas tebakan memiliki target massa >= 0.40 (Fresh/Rotten tepat, atau komoditas SemiFresh tepat)
            assigned_target_mass = labels_batch.gather(1, predicted_classes.unsqueeze(1)).squeeze(1)
            total_correct += int((assigned_target_mass >= 0.40).sum().item())
        else:
            total_correct += int((predicted_classes == labels_batch).sum().item())
        total_samples += batch_size

        progress_bar.set_postfix(
            loss=f"{total_loss / total_samples:.4f}",
            acc=f"{total_correct / total_samples:.4f}",
        )

    return total_loss / total_samples, total_correct / total_samples


def _run_validation_epoch(
    neural_network_model: nn.Module,
    validation_data_loader: DataLoader,
    loss_criterion: nn.Module,
    hardware_device: torch.device,
    epoch_label: str,
    number_of_classes: int = DEFAULT_NUMBER_OF_TARGET_CLASSES,
) -> Tuple[float, float, float, float, float]:
    """Menjalankan 1 putaran ujian (validasi) dan mengembalikan loss, acc, macro_f1, comm_acc, fresh_acc."""
    neural_network_model.eval()
    total_loss: float = 0.0
    total_correct: int = 0
    commodity_correct: int = 0
    freshness_correct: int = 0
    total_samples: int = 0
    all_true_list: List[np.ndarray] = []
    all_pred_list: List[np.ndarray] = []

    progress_bar = tqdm(validation_data_loader, desc=epoch_label, leave=False)
    with torch.no_grad():
        for images_batch, labels_batch in progress_bar:
            images_batch = images_batch.to(hardware_device, non_blocking=True)
            labels_batch = labels_batch.to(hardware_device, non_blocking=True)
            batch_size: int = images_batch.size(0)

            logits_batch: torch.Tensor = neural_network_model(images_batch)
            batch_loss: torch.Tensor = loss_criterion(logits_batch, labels_batch)
            predicted_classes: torch.Tensor = logits_batch.argmax(dim=1)

            total_loss += batch_loss.item() * batch_size
            total_correct += (predicted_classes == labels_batch).sum().item()

            commodity_correct += ((predicted_classes % 10) == (labels_batch % 10)).sum().item()
            freshness_correct += ((predicted_classes // 10) == (labels_batch // 10)).sum().item()
            total_samples += batch_size

            all_true_list.append(labels_batch.detach().cpu().numpy())
            all_pred_list.append(predicted_classes.detach().cpu().numpy())

    macro_f1: float = compute_macro_f1_score_numpy(
        true_indices=np.concatenate(all_true_list) if all_true_list else np.empty(0, dtype=np.int64),
        predicted_indices=np.concatenate(all_pred_list) if all_pred_list else np.empty(0, dtype=np.int64),
        number_of_classes=number_of_classes,
    )

    return (
        total_loss / total_samples,
        total_correct / total_samples,
        macro_f1,
        commodity_correct / total_samples,
        freshness_correct / total_samples,
    )


def collect_validation_logits_for_calibration(
    neural_network_model: nn.Module,
    validation_data_loader: DataLoader,
    hardware_device: torch.device,
    labels_configuration_dictionary: Dict[str, Any],
    semi_fresh_val_loader: Optional[DataLoader] = None,
) -> Dict[str, float]:
    """Mengekstrak logits pada val (+ semi_fresh_val bila ada) lalu menjalankan kalibrasi temperatur."""
    neural_network_model.eval()
    commodity_meta = labels_configuration_dictionary.get("commodity_metadata", {})
    ordered_commodities = sorted(commodity_meta.keys())

    fresh_indices = np.array(
        [int(commodity_meta[name]["fresh_class_idx"]) for name in ordered_commodities],
        dtype=np.int64,
    )
    rotten_indices = np.array(
        [int(commodity_meta[name]["rotten_class_idx"]) for name in ordered_commodities],
        dtype=np.int64,
    )

    val_logits_batches: List[np.ndarray] = []
    val_labels_batches: List[np.ndarray] = []
    with torch.no_grad():
        for images_batch, labels_batch in validation_data_loader:
            logits = neural_network_model(images_batch.to(hardware_device, non_blocking=True))
            val_logits_batches.append(logits.detach().cpu().numpy())
            val_labels_batches.append(labels_batch.detach().cpu().numpy())

    sf_logits_array: Optional[np.ndarray] = None
    sf_comm_array: Optional[np.ndarray] = None
    if semi_fresh_val_loader is not None and len(semi_fresh_val_loader.dataset) > 0:
        sf_dataset = semi_fresh_val_loader.dataset
        sf_folder_to_comm_idx: Dict[int, int] = {}
        for folder_idx, folder_name in enumerate(getattr(sf_dataset, "classes", [])):
            comm_name = folder_name.split("_", 1)[1] if "_" in folder_name else folder_name
            if comm_name in ordered_commodities:
                sf_folder_to_comm_idx[folder_idx] = ordered_commodities.index(comm_name)

        sf_logits_batches: List[np.ndarray] = []
        sf_comm_batches: List[int] = []
        with torch.no_grad():
            for images_batch, folder_labels_batch in semi_fresh_val_loader:
                logits = neural_network_model(images_batch.to(hardware_device, non_blocking=True))
                logits_np = logits.detach().cpu().numpy()
                labels_np = folder_labels_batch.detach().cpu().numpy()
                for row_i, f_idx in enumerate(labels_np):
                    if int(f_idx) in sf_folder_to_comm_idx:
                        sf_logits_batches.append(logits_np[row_i : row_i + 1])
                        sf_comm_batches.append(sf_folder_to_comm_idx[int(f_idx)])

        if sf_logits_batches:
            sf_logits_array = np.concatenate(sf_logits_batches, axis=0)
            sf_comm_array = np.array(sf_comm_batches, dtype=np.int64)

    return fit_vision_calibration_parameters_numpy(
        val_logits=np.concatenate(val_logits_batches, axis=0),
        val_labels=np.concatenate(val_labels_batches, axis=0),
        fresh_class_indices=fresh_indices,
        rotten_class_indices=rotten_indices,
        semi_fresh_val_logits=sf_logits_array,
        semi_fresh_commodity_indices=sf_comm_array,
    )


def run_training_and_validation_loop(
    neural_network_model: nn.Module,
    training_data_loader: DataLoader,
    validation_data_loader: DataLoader,
    loss_criterion: nn.CrossEntropyLoss,
    optimizer_instance: optim.Optimizer,
    scheduler_instance: CosineAnnealingLR,
    hardware_device: torch.device,
    target_class_names_list: List[str],
    checkpoint_destination_file_path: Path,
    maximum_epochs_count: int = DEFAULT_MAXIMUM_EPOCHS_COUNT,
    early_stopping_patience: int = DEFAULT_EARLY_STOPPING_PATIENCE,
    training_hyperparameters: Optional[Dict[str, Any]] = None,
) -> Tuple[nn.Module, Dict[str, List[float]]]:
    """Menjalankan siklus lengkap latihan & validasi lintas epoch, serta menyimpan model terbaik.

    Args:
        neural_network_model: Model PyTorch yang dilatih.
        training_data_loader: DataLoader untuk data latih.
        validation_data_loader: DataLoader untuk data validasi.
        loss_criterion: Fungsi loss CrossEntropyLoss dengan label smoothing.
        optimizer_instance: Optimizer AdamW.
        scheduler_instance: Pengatur penurunan learning rate (CosineAnnealingLR).
        hardware_device: Perangkat komputasi aktif.
        target_class_names_list: Daftar 20 nama kelas terurut alfabetis.
        checkpoint_destination_file_path: Path tujuan penyimpanan bobot terbaik (.pt).
        maximum_epochs_count: Jumlah epoch maksimal.
        early_stopping_patience: Batas kesabaran early stopping.

    Returns:
        Tuple berisi (model_dengan_bobot_terbaik, dictionary_riwayat_metrik).
    """
    metrics_history: Dict[str, List[float]] = {
        "train_loss": [],
        "train_accuracy": [],
        "val_loss": [],
        "val_accuracy": [],
        "val_macro_f1": [],
        "val_commodity_accuracy": [],
        "val_freshness_accuracy": [],
        "learning_rates": [],
    }

    resolved_arch_name: str = (
        str(training_hyperparameters.get("model_architecture", "MobileNetV3-Small-SingleHead-Tuned"))
        if training_hyperparameters is not None
        else "MobileNetV3-Small-SingleHead-Tuned"
    )
    resolved_smoothing: float = (
        float(training_hyperparameters.get("label_smoothing", DEFAULT_LABEL_SMOOTHING))
        if training_hyperparameters is not None
        else DEFAULT_LABEL_SMOOTHING
    )

    best_selection_score: float = 0.0
    best_val_accuracy: float = 0.0
    best_val_macro_f1: float = 0.0
    best_model_weights: Dict[str, Any] = copy.deepcopy(neural_network_model.state_dict())
    early_stopper = EarlyStoppingMonitor(patience_epochs_count=early_stopping_patience)
    training_start_time: float = time.time()

    print(f"\nMemulai Siklus Pelatihan [{resolved_arch_name}]: {maximum_epochs_count} Epochs pada {hardware_device.type.upper()}")
    print("=" * 92)

    for epoch_number in range(1, maximum_epochs_count + 1):
        epoch_start_time: float = time.time()

        # --- FASE 1 & 2: Latihan (Train) lalu Ujian (Validation) ---
        train_loss, train_accuracy = _run_train_epoch(
            neural_network_model=neural_network_model,
            training_data_loader=training_data_loader,
            loss_criterion=loss_criterion,
            optimizer_instance=optimizer_instance,
            hardware_device=hardware_device,
            epoch_label=f"Epoch {epoch_number:02d}/{maximum_epochs_count:02d} [Train]",
            label_smoothing=resolved_smoothing,
        )
        val_loss, val_accuracy, val_macro_f1, val_comm_accuracy, val_fresh_accuracy = _run_validation_epoch(
            neural_network_model=neural_network_model,
            validation_data_loader=validation_data_loader,
            loss_criterion=loss_criterion,
            hardware_device=hardware_device,
            epoch_label=f"Epoch {epoch_number:02d}/{maximum_epochs_count:02d} [Val  ]",
            number_of_classes=len(target_class_names_list),
        )

        # --- FASE 3: Turunkan Learning Rate & Catat Riwayat Metrik ---
        scheduler_instance.step()
        current_learning_rate: float = optimizer_instance.param_groups[-1]["lr"]

        metrics_history["train_loss"].append(train_loss)
        metrics_history["train_accuracy"].append(train_accuracy)
        metrics_history["val_loss"].append(val_loss)
        metrics_history["val_accuracy"].append(val_accuracy)
        metrics_history["val_macro_f1"].append(val_macro_f1)
        metrics_history["val_commodity_accuracy"].append(val_comm_accuracy)
        metrics_history["val_freshness_accuracy"].append(val_fresh_accuracy)
        metrics_history["learning_rates"].append(current_learning_rate)

        # --- FASE 4: Simpan Checkpoint Berdasarkan Gabungan Val Accuracy & Macro-F1 ---
        # Menggunakan 0.5*Acc + 0.5*MacroF1 agar kelas minoritas (Beef, Chicken, Mango) wajib ikut bagus
        composite_selection_score: float = 0.5 * val_accuracy + 0.5 * val_macro_f1
        checkpoint_badge: str = ""
        if composite_selection_score > best_selection_score:
            best_selection_score = composite_selection_score
            best_val_accuracy = val_accuracy
            best_val_macro_f1 = val_macro_f1
            best_model_weights = copy.deepcopy(neural_network_model.state_dict())
            checkpoint_badge = "★ [CHECKPOINT TUNED TERSIMPAN]"

            resolved_hyperparameters: Dict[str, Any] = {
                "model_architecture": resolved_arch_name,
                "pretrained_weights": "ImageNet-1K",
                "number_of_target_classes": len(target_class_names_list),
                "initial_learning_rate": DEFAULT_INITIAL_LEARNING_RATE,
                "minimum_learning_rate_cosine": DEFAULT_MINIMUM_LEARNING_RATE_COSINE,
                "weight_decay_coefficient": DEFAULT_WEIGHT_DECAY_COEFFICIENT,
                "maximum_training_epochs": maximum_epochs_count,
                "early_stopping_patience": early_stopping_patience,
                "label_smoothing": resolved_smoothing,
                "random_seed": DEFAULT_REPRODUCIBILITY_SEED,
            }
            if training_hyperparameters is not None:
                resolved_hyperparameters.update(training_hyperparameters)

            checkpoint_destination_file_path.parent.mkdir(parents=True, exist_ok=True)
            checkpoint_payload: Dict[str, Any] = {
                "epoch": epoch_number,
                "model_architecture": resolved_arch_name,
                "model_state_dict": neural_network_model.state_dict(),
                "optimizer_state_dict": optimizer_instance.state_dict(),
                "best_validation_accuracy": float(best_val_accuracy),
                "best_validation_macro_f1": float(best_val_macro_f1),
                "best_validation_loss": float(val_loss),
                "val_commodity_accuracy": float(val_comm_accuracy),
                "val_freshness_accuracy": float(val_fresh_accuracy),
                "target_class_names": target_class_names_list,
                "class_to_idx": {name: idx for idx, name in enumerate(target_class_names_list)},
                "hyperparameters": resolved_hyperparameters,
            }
            torch.save(checkpoint_payload, checkpoint_destination_file_path)

        epoch_duration_seconds: float = time.time() - epoch_start_time
        print(
            f"Epoch {epoch_number:02d}/{maximum_epochs_count:02d} | "
            f"Loss: {train_loss:.4f}/{val_loss:.4f} | "
            f"Acc: {train_accuracy * 100:.2f}%/{val_accuracy * 100:.2f}% | "
            f"F1: {val_macro_f1 * 100:.2f}% | "
            f"Comm: {val_comm_accuracy * 100:.2f}% | "
            f"Fresh: {val_fresh_accuracy * 100:.2f}% | "
            f"LR: {current_learning_rate:.1e} | {epoch_duration_seconds:.1f}s {checkpoint_badge}"
        )

        # --- FASE 5: Cek Early Stopping pada Skor Komposit ---
        early_stopper.evaluate_epoch_progress(composite_selection_score)
        if early_stopper.is_early_stopping_triggered:
            print(
                f"\n[EARLY STOPPING]: Skor validasi tidak membaik setelah "
                f"{early_stopping_patience} epoch berturut-turut. Pelatihan dihentikan secara aman."
            )
            break

    total_minutes: float = (time.time() - training_start_time) / 60.0
    print("=" * 92)
    print(f"Pelatihan Selesai dalam {total_minutes:.2f} menit")
    print(
        f"Validasi Terbaik -> Acc: {best_val_accuracy * 100:.2f}% | Macro-F1: {best_val_macro_f1 * 100:.2f}%"
    )
    print(f"Lokasi Checkpoint Tersimpan: {checkpoint_destination_file_path.resolve()}")

    neural_network_model.load_state_dict(best_model_weights)
    return neural_network_model, metrics_history


def parse_command_line_arguments() -> argparse.Namespace:
    """Membaca parameter CLI (seperti --epochs, --batch-size) saat skrip dijalankan dari terminal.

    Returns:
        Objek argparse.Namespace berisi nilai parameter latihan.
    """
    argument_parser = argparse.ArgumentParser(
        description="Skrip Pelatihan Tuned Single-Head MobileNetV3-Small (Food Freshness Predictor)"
    )
    argument_parser.add_argument("--epochs", type=int, default=DEFAULT_MAXIMUM_EPOCHS_COUNT)
    argument_parser.add_argument("--batch-size", type=int, default=DEFAULT_TRAINING_BATCH_SIZE)
    argument_parser.add_argument("--learning-rate", type=float, default=DEFAULT_INITIAL_LEARNING_RATE)
    argument_parser.add_argument("--backbone-lr-factor", type=float, default=DEFAULT_BACKBONE_LR_FACTOR)
    argument_parser.add_argument("--weight-decay", type=float, default=DEFAULT_WEIGHT_DECAY_COEFFICIENT)
    argument_parser.add_argument("--patience", type=int, default=DEFAULT_EARLY_STOPPING_PATIENCE)
    argument_parser.add_argument("--label-smoothing", type=float, default=DEFAULT_LABEL_SMOOTHING)
    argument_parser.add_argument(
        "--arch",
        type=str,
        default=DEFAULT_MODEL_ARCHITECTURE,
        choices=["mobilenet_v3_small", "mobilenet_v3_large"],
        help="Arsitektur backbone MobileNetV3 (small untuk paling ringan, large untuk akurasi tekstur daging tertinggi).",
    )
    argument_parser.add_argument(
        "--disable-semi-fresh-train",
        action="store_true",
        help="Matikan penggabungan soft-target SemiFresh (0.5/0.5) saat training.",
    )
    return argument_parser.parse_args()


def main() -> None:
    """Titik masuk utama saat menjalankan pelatihan lewat terminal: python -m ml.src.train."""
    cli_args = parse_command_line_arguments()
    enforce_reproducibility_seed(DEFAULT_REPRODUCIBILITY_SEED)

    # --- 1. Siapkan Lokasi Folder Data, Label, & Checkpoint ---
    project_root: Path = Path(__file__).resolve().parents[2]
    processed_dir: Path = project_root / "ml" / "data" / "processed"
    labels_configuration_path: Path = project_root / "ml" / "data" / "labels.json"
    checkpoints_dir: Path = project_root / "ml" / "models" / "checkpoints"
    artifacts_dir: Path = project_root / "ml" / "models" / "artifacts"
    checkpoint_path: Path = checkpoints_dir / DEFAULT_CHECKPOINT_FILENAME
    calibration_json_path: Path = artifacts_dir / DEFAULT_CALIBRATION_FILENAME

    hardware_device: torch.device = detect_optimal_hardware_computing_device()
    use_semi_fresh_soft_targets: bool = not cli_args.disable_semi_fresh_train

    # --- 2. Siapkan DataLoader & Validasi Urutan Kelas Terhadap labels.json ---
    data_loaders = create_data_loaders(
        processed_dataset_root_directory=processed_dir,
        batch_size=cli_args.batch_size,
        number_of_workers=0 if os.name == "nt" else 2,
        use_weighted_sampler=True,
        labels_configuration_path=labels_configuration_path,
        include_semi_fresh_in_train=use_semi_fresh_soft_targets,
        label_smoothing=cli_args.label_smoothing,
    )

    target_class_names: List[str] = list(data_loaders["train"].dataset.classes)
    semi_fresh_train_count: int = int(getattr(data_loaders["train"].dataset, "semi_fresh_sample_count", 0))
    if semi_fresh_train_count > 0:
        print(f"Soft-Target SemiFresh Aktif : {semi_fresh_train_count:,} citra transisi (target 0.5 Fresh + 0.5 Rotten)")

    # --- 3. Bangun Model, Differential AdamW, dan CosineAnnealingLR ---
    mobilenet_model = build_mobilenet_v3_classifier(
        number_of_target_classes=len(target_class_names),
        hardware_device=hardware_device,
        architecture_name=cli_args.arch,
    )
    loss_criterion = nn.CrossEntropyLoss(label_smoothing=cli_args.label_smoothing)
    optimizer_instance = build_differential_adamw_optimizer(
        mobilenet_model=mobilenet_model,
        head_learning_rate=cli_args.learning_rate,
        backbone_lr_factor=cli_args.backbone_lr_factor,
        weight_decay=cli_args.weight_decay,
    )
    lr_scheduler = CosineAnnealingLR(
        optimizer=optimizer_instance,
        T_max=cli_args.epochs,
        eta_min=DEFAULT_MINIMUM_LEARNING_RATE_COSINE,
    )

    arch_display_name: str = (
        "MobileNetV3-Large-SingleHead-Tuned"
        if "large" in cli_args.arch.lower()
        else "MobileNetV3-Small-SingleHead-Tuned"
    )
    actual_training_hyperparameters: Dict[str, Any] = {
        "model_architecture": arch_display_name,
        "backbone_name": cli_args.arch,
        "number_of_target_classes": len(target_class_names),
        "batch_size": cli_args.batch_size,
        "initial_learning_rate": cli_args.learning_rate,
        "backbone_lr_factor": cli_args.backbone_lr_factor,
        "minimum_learning_rate_cosine": DEFAULT_MINIMUM_LEARNING_RATE_COSINE,
        "weight_decay_coefficient": cli_args.weight_decay,
        "maximum_training_epochs": cli_args.epochs,
        "early_stopping_patience": cli_args.patience,
        "label_smoothing": cli_args.label_smoothing,
        "semi_fresh_soft_targets_count": semi_fresh_train_count,
        "random_seed": DEFAULT_REPRODUCIBILITY_SEED,
    }

    # --- 4. Jalankan Latihan ---
    trained_best_model, training_history = run_training_and_validation_loop(
        neural_network_model=mobilenet_model,
        training_data_loader=data_loaders["train"],
        validation_data_loader=data_loaders["val"],
        loss_criterion=loss_criterion,
        optimizer_instance=optimizer_instance,
        scheduler_instance=lr_scheduler,
        hardware_device=hardware_device,
        target_class_names_list=target_class_names,
        checkpoint_destination_file_path=checkpoint_path,
        maximum_epochs_count=cli_args.epochs,
        early_stopping_patience=cli_args.patience,
        training_hyperparameters=actual_training_hyperparameters,
    )

    # --- 5. Kalibrasi Temperatur Otomatis pada Data Validasi (Confidence & Freshness Score) ---
    labels_payload: Dict[str, Any] = json.loads(labels_configuration_path.read_text(encoding="utf-8"))
    calibration_parameters = collect_validation_logits_for_calibration(
        neural_network_model=trained_best_model,
        validation_data_loader=data_loaders["val"],
        hardware_device=hardware_device,
        labels_configuration_dictionary=labels_payload,
        semi_fresh_val_loader=data_loaders.get("semi_fresh_val"),
    )
    print(
        "Kalibrasi Temperatur Selesai -> "
        f"T_logit: {calibration_parameters['logit_temperature']:.4f} | "
        f"T_fresh: {calibration_parameters['freshness_temperature']:.4f} | "
        f"b_fresh: {calibration_parameters['freshness_logit_bias']:+.4f}"
    )

    if checkpoint_path.exists():
        saved_ckpt = torch.load(checkpoint_path, map_location="cpu")
        if isinstance(saved_ckpt, dict):
            saved_ckpt["calibration"] = calibration_parameters
            torch.save(saved_ckpt, checkpoint_path)

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    calibration_json_path.write_text(json.dumps(calibration_parameters, indent=2), encoding="utf-8")
    print(f"Parameter Kalibrasi Tersimpan : {calibration_json_path.resolve()}")

    history_path: Path = checkpoints_dir / "training_history_singlehead_tuned.json"
    history_path.write_text(json.dumps(training_history, indent=2), encoding="utf-8")
    print(f"Riwayat Metrik Pelatihan Tersimpan: {history_path.resolve()}")


if __name__ == "__main__":
    main()
