"""Modul ekspor model PyTorch (.pt) ke format ONNX (.onnx) agar inferensi di CPU jauh lebih cepat.

Alur besar file ini:
1. export_mobilenet_to_onnx: Memuat checkpoint PyTorch lalu menyimpannya sebagai grafik ONNX.
2. verify_onnx_model_parity: Memastikan hasil prediksi ONNX sama persis dengan PyTorch.
3. benchmark_pytorch_vs_onnx: Membandingkan kecepatan (ms) PyTorch vs ONNX Runtime di CPU.
"""

import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import torch
import torch.nn as nn

from ml.src.evaluate import load_trained_mobilenet_checkpoint

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
module_logger = logging.getLogger("onnx_export_service")

TARGET_SPATIAL_IMAGE_SIZE: int = 224
DEFAULT_ONNX_OPSET_VERSION: int = 14


def safe_convert_tensor_to_numpy(input_tensor: torch.Tensor) -> np.ndarray:
    """Mengubah Tensor PyTorch menjadi array NumPy dengan aman lintas versi NumPy 1.x dan 2.x.

    Args:
        input_tensor: Tensor PyTorch yang akan dikonversi.

    Returns:
        Array NumPy dengan bentuk dan nilai yang sama persis.
    """
    cpu_tensor: torch.Tensor = input_tensor.detach().cpu()
    try:
        return cpu_tensor.numpy()
    except RuntimeError:
        # Fallback aman jika terjadi ketidakcocokan ABI antara PyTorch dan NumPy 2.0+
        module_logger.debug("Menggunakan fallback tolist() untuk konversi tensor ke numpy.")
        return np.array(cpu_tensor.tolist(), dtype=np.float32)


def _create_onnx_cpu_session(onnx_file_path: Path, limit_threads: bool = False) -> Any:
    """Membuka sesi ONNX Runtime di CPU dengan optimasi grafik maksimal.

    Args:
        onnx_file_path: Path ke file model .onnx.
        limit_threads: Jika True, batasi jumlah thread CPU (1..4) agar benchmark stabil.

    Returns:
        Objek onnxruntime.InferenceSession yang siap menjalankan prediksi.
    """
    try:
        import onnxruntime as ort
    except ImportError as import_error:
        raise ImportError("Pustaka 'onnxruntime' belum terpasang. Jalankan: pip install onnxruntime") from import_error

    session_options = ort.SessionOptions()
    session_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    if limit_threads:
        session_options.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))

    return ort.InferenceSession(
        str(onnx_file_path),
        sess_options=session_options,
        providers=["CPUExecutionProvider"],
    )


def export_mobilenet_to_onnx(
    checkpoint_file_path: Path,
    output_onnx_file_path: Optional[Path] = None,
    opset_version: int = DEFAULT_ONNX_OPSET_VERSION,
    enable_dynamic_batching: bool = True,
) -> Path:
    """Mengonversi file checkpoint PyTorch (.pt) menjadi file model ONNX (.onnx).

    Args:
        checkpoint_file_path: Path ke file checkpoint (.pt).
        output_onnx_file_path: Path tujuan file .onnx (opsional; default ke folder artifacts/).
        opset_version: Versi standar operator ONNX (default: 14).
        enable_dynamic_batching: Jika True, model ONNX bisa menerima jumlah foto (batch) fleksibel.

    Returns:
        Path file .onnx yang berhasil dibuat.
    """
    if not checkpoint_file_path.exists():
        raise FileNotFoundError(f"Berkas checkpoint tidak ditemukan pada: {checkpoint_file_path}")

    # --- 1. Tentukan Lokasi File Keluaran .onnx ---
    if output_onnx_file_path is None:
        artifacts_dir: Path = checkpoint_file_path.parent.parent / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        resolved_onnx_path: Path = artifacts_dir / f"{checkpoint_file_path.stem}.onnx"
    else:
        resolved_onnx_path = output_onnx_file_path
        resolved_onnx_path.parent.mkdir(parents=True, exist_ok=True)

    module_logger.info("Memulai ekspor model: %s -> %s", checkpoint_file_path.name, resolved_onnx_path.name)

    # --- 2. Muat Model PyTorch di CPU Menggunakan Helper Bersama ---
    cpu_device = torch.device("cpu")
    pytorch_model, _ = load_trained_mobilenet_checkpoint(
        checkpoint_file_path=checkpoint_file_path,
        hardware_computing_device=cpu_device,
    )

    # --- 3. Buat Contoh Input Kosong (Dummy Tensor) & Ekspor ke ONNX ---
    # ONNX melacak alur perhitungan model dengan cara melewatkan 1 tensor contoh [1, 3, 224, 224].
    dummy_input = torch.zeros(1, 3, TARGET_SPATIAL_IMAGE_SIZE, TARGET_SPATIAL_IMAGE_SIZE, device=cpu_device)
    dynamic_axes: Optional[Dict[str, Dict[int, str]]] = (
        {"input_image_tensor": {0: "batch_size"}, "output_logits_tensor": {0: "batch_size"}}
        if enable_dynamic_batching
        else None
    )

    torch.onnx.export(
        model=pytorch_model,
        args=dummy_input,
        f=str(resolved_onnx_path),
        export_params=True,
        opset_version=opset_version,
        do_constant_folding=True,  # Menyederhanakan operasi konstanta agar eksekusi lebih cepat
        input_names=["input_image_tensor"],
        output_names=["output_logits_tensor"],
        dynamic_axes=dynamic_axes,
    )

    size_mb: float = resolved_onnx_path.stat().st_size / (1024**2)
    module_logger.info("Ekspor ONNX selesai: %s (%.2f MB)", resolved_onnx_path.resolve(), size_mb)
    return resolved_onnx_path


def verify_onnx_model_parity(
    pytorch_model: nn.Module,
    onnx_file_path: Path,
    tolerance_threshold: float = 1e-4,
) -> Dict[str, Any]:
    """Memastikan hasil prediksi ONNX Runtime sama (identik) dengan PyTorch untuk input yang sama.

    Args:
        pytorch_model: Model PyTorch dalam mode evaluasi.
        onnx_file_path: Path ke file model .onnx.
        tolerance_threshold: Batas maksimal selisih angka yang masih dianggap sama (default: 1e-4).

    Returns:
        Dictionary berisi status validasi, selisih maksimum, selisih rata-rata, dan kelas teratas.
    """
    cpu_device = torch.device("cpu")
    pytorch_model.to(cpu_device).eval()

    onnx_session = _create_onnx_cpu_session(onnx_file_path)
    test_tensor = torch.randn(1, 3, TARGET_SPATIAL_IMAGE_SIZE, TARGET_SPATIAL_IMAGE_SIZE, device=cpu_device)
    test_numpy: np.ndarray = safe_convert_tensor_to_numpy(test_tensor)

    # --- 1. Hitung Probabilitas Versi PyTorch ---
    with torch.inference_mode():
        pytorch_probs_tensor = torch.softmax(pytorch_model(test_tensor), dim=1).squeeze(0)
        pytorch_probs: np.ndarray = safe_convert_tensor_to_numpy(pytorch_probs_tensor)

    # --- 2. Hitung Probabilitas Versi ONNX Runtime (Softmax Pakai NumPy Murni) ---
    input_name: str = onnx_session.get_inputs()[0].name
    raw_onnx_logits: np.ndarray = onnx_session.run(None, {input_name: test_numpy})[0]
    shifted_logits: np.ndarray = raw_onnx_logits - np.max(raw_onnx_logits, axis=-1, keepdims=True)
    exp_logits: np.ndarray = np.exp(shifted_logits)
    onnx_probs: np.ndarray = (exp_logits / np.sum(exp_logits, axis=-1, keepdims=True)).squeeze(0)

    # --- 3. Bandingkan Selisih Angka Keduanya ---
    abs_diff: np.ndarray = np.abs(pytorch_probs - onnx_probs)
    max_diff: float = float(np.max(abs_diff))
    mean_diff: float = float(np.mean(abs_diff))

    return {
        "is_parity_verified": max_diff < tolerance_threshold,
        "maximum_absolute_difference": max_diff,
        "mean_absolute_difference": mean_diff,
        "tolerance_threshold": tolerance_threshold,
        "pytorch_top_class": int(np.argmax(pytorch_probs)),
        "onnx_top_class": int(np.argmax(onnx_probs)),
    }


def benchmark_pytorch_vs_onnx(
    pytorch_model: nn.Module,
    onnx_file_path: Path,
    number_of_iterations: int = 100,
    warmup_iterations: int = 10,
) -> Dict[str, Any]:
    """Mengukur dan membandingkan kecepatan (latensi ms) CPU antara PyTorch vs ONNX Runtime.

    Args:
        pytorch_model: Model PyTorch siap evaluasi.
        onnx_file_path: Path ke file model .onnx.
        number_of_iterations: Jumlah pengulangan pengukuran waktu (default: 100).
        warmup_iterations: Jumlah pemanasan awal sebelum stopwatch dinyalakan (default: 10).

    Returns:
        Dictionary berisi median ms, p95 ms, rasio percepatan (speedup), dan reduksi waktu (%).
    """
    cpu_device = torch.device("cpu")
    pytorch_model.to(cpu_device).eval()

    onnx_session = _create_onnx_cpu_session(onnx_file_path, limit_threads=True)
    onnx_input_name: str = onnx_session.get_inputs()[0].name

    dummy_tensor = torch.randn(1, 3, TARGET_SPATIAL_IMAGE_SIZE, TARGET_SPATIAL_IMAGE_SIZE, device=cpu_device)
    onnx_feed_dict: Dict[str, np.ndarray] = {onnx_input_name: safe_convert_tensor_to_numpy(dummy_tensor)}

    # --- 1. Pemanasan (Warm-up) agar Cache CPU Siap ---
    for _ in range(warmup_iterations):
        with torch.inference_mode():
            pytorch_model(dummy_tensor)
        onnx_session.run(None, onnx_feed_dict)

    # --- 2. Ukur Latensi PyTorch CPU ---
    pytorch_latencies: List[float] = []
    for _ in range(number_of_iterations):
        start_time: float = time.perf_counter()
        with torch.inference_mode():
            pytorch_model(dummy_tensor)
        pytorch_latencies.append((time.perf_counter() - start_time) * 1000.0)

    # --- 3. Ukur Latensi ONNX Runtime CPU ---
    onnx_latencies: List[float] = []
    for _ in range(number_of_iterations):
        start_time = time.perf_counter()
        onnx_session.run(None, onnx_feed_dict)
        onnx_latencies.append((time.perf_counter() - start_time) * 1000.0)

    # --- 4. Hitung Statistik Median, p95, dan Rasio Percepatan ---
    pytorch_median_ms: float = float(np.median(pytorch_latencies))
    pytorch_p95_ms: float = float(np.percentile(pytorch_latencies, 95))
    onnx_median_ms: float = float(np.median(onnx_latencies))
    onnx_p95_ms: float = float(np.percentile(onnx_latencies, 95))

    speedup_ratio: float = pytorch_median_ms / onnx_median_ms if onnx_median_ms > 0 else 1.0
    latency_reduction: float = (
        ((pytorch_median_ms - onnx_median_ms) / pytorch_median_ms) * 100.0 if pytorch_median_ms > 0 else 0.0
    )

    return {
        "pytorch_median_ms": round(pytorch_median_ms, 2),
        "pytorch_p95_ms": round(pytorch_p95_ms, 2),
        "onnx_median_ms": round(onnx_median_ms, 2),
        "onnx_p95_ms": round(onnx_p95_ms, 2),
        "speedup_ratio": round(speedup_ratio, 2),
        "latency_reduction_percent": round(latency_reduction, 2),
        "number_of_iterations": number_of_iterations,
    }


if __name__ == "__main__":
    import argparse

    cli_parser = argparse.ArgumentParser(
        description="Ekspor dan Benchmark Model PyTorch MobileNetV3 ke Format ONNX"
    )
    cli_parser.add_argument("--checkpoint", type=str, default="ml/models/checkpoints/mobilenetv3_best_collab.pt")
    cli_parser.add_argument("--output", type=str, default=None)
    cli_parser.add_argument("--benchmark", action="store_true")
    cli_args = cli_parser.parse_args()

    checkpoint_path = Path(cli_args.checkpoint)
    if not checkpoint_path.exists():
        print(f"Berkas checkpoint tidak ditemukan: {checkpoint_path.resolve()}")
    else:
        generated_onnx_path = export_mobilenet_to_onnx(
            checkpoint_file_path=checkpoint_path,
            output_onnx_file_path=Path(cli_args.output) if cli_args.output else None,
        )
        print(f"Berkas ONNX berhasil dibuat pada: {generated_onnx_path.resolve()}")

        if cli_args.benchmark:
            print("\nMenjalankan verifikasi paritas numerik dan benchmark latensi...")
            loaded_model, _ = load_trained_mobilenet_checkpoint(checkpoint_path, torch.device("cpu"))

            parity_results = verify_onnx_model_parity(loaded_model, generated_onnx_path)
            status_text: str = "VALID (Presisi Tinggi)" if parity_results["is_parity_verified"] else "TIDAK VALID"
            print(f"Status Paritas Numerik: {status_text}")
            print(f"Maksimum Selisih Absolut: {parity_results['maximum_absolute_difference']:.6e}")

            benchmark_results = benchmark_pytorch_vs_onnx(loaded_model, generated_onnx_path)
            print("\n=== HASIL BENCHMARK LATENSI CPU (100 ITERASI) ===")
            print(f"PyTorch CPU (Median / p95) : {benchmark_results['pytorch_median_ms']:.2f} ms / {benchmark_results['pytorch_p95_ms']:.2f} ms")
            print(f"ONNX Runtime (Median / p95): {benchmark_results['onnx_median_ms']:.2f} ms / {benchmark_results['onnx_p95_ms']:.2f} ms")
            print(
                f"Rasio Percepatan (Speedup) : {benchmark_results['speedup_ratio']:.2f}x Lebih Cepat "
                f"({benchmark_results['latency_reduction_percent']:.1f}% reduksi waktu)"
            )
