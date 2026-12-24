"""Pipeline persiapan foto (preprocessing) & augmentasi untuk MobileNetV3-Small.

Tugas utama file ini: mengubah foto makanan biasa (JPG/PNG/WEBP) menjadi
kotak angka (Tensor PyTorch berukuran [1, 3, 224, 224]) yang siap dibaca model AI.
"""

import io
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import torch
from PIL import Image, ImageOps
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import datasets, transforms

# --- Konstanta Standar MobileNetV3 (ImageNet) ---
# MobileNetV3 dilatih dengan data ImageNet, jadi warna foto harus disesuaikan
# dengan rata-rata (mean) dan sebaran (std) warna ImageNet ini.
IMAGENET_NORMALIZATION_MEAN: List[float] = [0.485, 0.456, 0.406]
IMAGENET_NORMALIZATION_STD: List[float] = [0.229, 0.224, 0.225]
TARGET_IMAGE_INPUT_SIZE: int = 224
INTERMEDIATE_RESIZE_SIZE: int = 256

# Palet latar realistis untuk mengganti latar transparan PNG saat training (mencegah shortcut latar putih)
REALISTIC_ALPHA_BACKGROUNDS_RGB: List[Tuple[int, int, int]] = [
    (255, 255, 255),  # Putih bersih (studio / piring putih)
    (235, 232, 226),  # Putih hangat / dinding dapur
    (206, 178, 145),  # Meja kayu terang
    (168, 172, 176),  # Meja stainless / abu netral
    (122, 128, 136),  # Rak kulkas redup
    (58, 56, 54),     # Permukaan gelap
]


def load_and_standardize_image(
    raw_image_input: Union[bytes, Path, str, Image.Image],
    alpha_background_rgb: Optional[Tuple[int, int, int]] = None,
) -> Image.Image:
    """Membuka foto, meluruskan rotasi kamera (EXIF), dan mengubahnya ke format RGB 3-warna.

    Args:
        raw_image_input: Foto berupa bytes (dari API), path file, atau objek PIL.Image.
        alpha_background_rgb: Warna RGB latar untuk gambar PNG transparan (default: putih).

    Returns:
        Objek PIL.Image yang sudah tegak dan punya tepat 3 channel warna (RGB).
    """
    # --- 1. Buka Foto Sesuai Tipe Masukannya ---
    # Mendukung input dari API (bytes), file di disk (Path/str), atau gambar di memori (PIL).
    if isinstance(raw_image_input, bytes):
        opened_image: Image.Image = Image.open(io.BytesIO(raw_image_input))
    elif isinstance(raw_image_input, (Path, str)):
        opened_image = Image.open(str(raw_image_input))
    elif isinstance(raw_image_input, Image.Image):
        opened_image = raw_image_input
    else:
        raise ValueError(f"Tipe input citra tidak didukung: {type(raw_image_input)}")

    # --- 2. Luruskan Orientasi Foto Kamera HP (EXIF) ---
    # Foto HP sering tersimpan miring secara mentah dan hanya diputar lewat metadata EXIF.
    oriented_image: Image.Image = ImageOps.exif_transpose(opened_image)

    # --- 3. Tempel Foto Transparan (PNG) ke Kanvas Latar ---
    # Saat inferensi memakai putih deterministik; saat training dapat diacak agar model tidak menghafal latar putih.
    has_transparency: bool = oriented_image.mode in ("RGBA", "LA") or (
        oriented_image.mode == "P" and "transparency" in oriented_image.info
    )
    if has_transparency:
        fill_rgb: Tuple[int, int, int] = alpha_background_rgb or (255, 255, 255)
        rgba_image: Image.Image = oriented_image.convert("RGBA")
        background_canvas: Image.Image = Image.new(
            "RGBA", rgba_image.size, (*fill_rgb, 255)
        )
        return Image.alpha_composite(background_canvas, rgba_image).convert("RGB")

    # --- 4. Konversi Standar ke 3-Channel RGB ---
    # Model MobileNetV3 selalu meminta tepat 3 channel warna (Red, Green, Blue).
    return oriented_image.convert("RGB")


class StandardizedPilImageLoader:
    """Pembungkus loader untuk ImageFolder agar semua foto lewat load_and_standardize_image."""

    def __init__(self, randomize_alpha_background: bool = False) -> None:
        self.randomize_alpha_background: bool = randomize_alpha_background

    def __call__(self, file_path_string: str) -> Image.Image:
        """Memuat satu foto dari path file dan mengembalikannya dalam format RGB tegak."""
        chosen_bg = (
            random.choice(REALISTIC_ALPHA_BACKGROUNDS_RGB)
            if self.randomize_alpha_background
            else (255, 255, 255)
        )
        return load_and_standardize_image(Path(file_path_string), alpha_background_rgb=chosen_bg)


class LetterboxImagePadding:
    """Mengubah ukuran foto tanpa membuatnya gepeng, lalu mengisi sisa ruang dengan warna putih.

    Berguna untuk foto portrait/landscape agar bentuk buah/daging tidak terdistorsi.
    """

    def __init__(
        self,
        target_spatial_size: int = TARGET_IMAGE_INPUT_SIZE,
        padding_fill_color: Tuple[int, int, int] = (255, 255, 255),
    ) -> None:
        """Menyiapkan ukuran target persegi dan warna latar pengisi.

        Args:
            target_spatial_size: Ukuran sisi persegi target dalam piksel (default: 224).
            padding_fill_color: Warna RGB kanvas pengisi (default: putih).
        """
        self.target_spatial_size: int = target_spatial_size
        self.padding_fill_color: Tuple[int, int, int] = padding_fill_color

    def __call__(self, input_pil_image: Image.Image) -> Image.Image:
        """Mengecilkan foto sesuai rasio asli dan menempelkannya di tengah kanvas persegi."""
        original_width, original_height = input_pil_image.size
        scale_ratio: float = min(
            self.target_spatial_size / float(original_width),
            self.target_spatial_size / float(original_height),
        )
        new_width: int = max(1, int(round(original_width * scale_ratio)))
        new_height: int = max(1, int(round(original_height * scale_ratio)))

        resized_image: Image.Image = input_pil_image.resize(
            (new_width, new_height), resample=Image.Resampling.BILINEAR
        )

        square_canvas: Image.Image = Image.new(
            "RGB", (self.target_spatial_size, self.target_spatial_size), self.padding_fill_color
        )
        offset_left: int = (self.target_spatial_size - new_width) // 2
        offset_top: int = (self.target_spatial_size - new_height) // 2
        square_canvas.paste(resized_image, (offset_left, offset_top))
        return square_canvas


class RandomLetterboxSimulation:
    """Mensimulasikan strip letterbox foto kamera HP (3:4, 4:3, 9:16) saat training.

    Menghilangkan train/serve skew: saat inferensi, foto persegi panjang diberi padding putih
    oleh LetterboxImagePadding. Transformasi ini melatih seluruh 20 kelas (termasuk Chicken
    yang di Roboflow ber-padding hitam) agar kebal terhadap bar letterbox putih maupun gelap.
    """

    def __init__(
        self,
        probability: float = 0.35,
        target_spatial_size: int = TARGET_IMAGE_INPUT_SIZE,
    ) -> None:
        self.probability: float = probability
        self.target_spatial_size: int = target_spatial_size

    def __call__(self, input_pil_image: Image.Image) -> Image.Image:
        if random.random() >= self.probability:
            return input_pil_image

        width_px, height_px = input_pil_image.size
        if width_px < 16 or height_px < 16:
            return input_pil_image

        # Potong ringan salah satu sisi (65% - 88%) untuk meniru rasio 3:4 atau 9:16 tanpa membuang pusat objek
        keep_fraction: float = random.uniform(0.65, 0.88)
        if random.random() < 0.5:
            crop_w = max(8, int(round(width_px * keep_fraction)))
            left_px = (width_px - crop_w) // 2
            rectangular_crop = input_pil_image.crop((left_px, 0, left_px + crop_w, height_px))
        else:
            crop_h = max(8, int(round(height_px * keep_fraction)))
            top_px = (height_px - crop_h) // 2
            rectangular_crop = input_pil_image.crop((0, top_px, width_px, top_px + crop_h))

        # 70% putih (sama persis dengan LetterboxImagePadding saat inferensi), 30% netral/gelap
        border_fill = (
            (255, 255, 255)
            if random.random() < 0.70
            else random.choice([(128, 128, 128), (20, 20, 20), (210, 190, 165)])
        )
        return LetterboxImagePadding(
            target_spatial_size=self.target_spatial_size,
            padding_fill_color=border_fill,
        )(rectangular_crop)


def get_image_transform_pipeline(
    split_partition_name: str = "train",
) -> transforms.Compose:
    """Menyusun urutan transformasi foto PyTorch untuk latihan (train) atau uji/prediksi.

    Args:
        split_partition_name: Nama partisi ('train', 'val', 'test', atau 'inference').

    Returns:
        Objek transforms.Compose yang mengubah PIL.Image menjadi Tensor ternormalisasi.
    """
    # --- 1. Pipeline Data Latih (Dengan Augmentasi Dunia Nyata & Anti-Shortcut) ---
    # Menyelaraskan skala crop (0.65..1.0), simulasi letterbox HP, variasi lampu/kulkas, blur ringan,
    # dan RandomErasing. Hue tetap dikunci 0.0 agar indikator warna segar vs busuk tidak rusak.
    if split_partition_name.lower().strip() == "train":
        return transforms.Compose(
            [
                transforms.RandomResizedCrop(
                    size=TARGET_IMAGE_INPUT_SIZE,
                    scale=(0.65, 1.0),
                    ratio=(0.80, 1.25),
                    interpolation=transforms.InterpolationMode.BILINEAR,
                ),
                RandomLetterboxSimulation(
                    probability=0.35,
                    target_spatial_size=TARGET_IMAGE_INPUT_SIZE,
                ),
                transforms.RandomHorizontalFlip(p=0.5),
                transforms.RandomVerticalFlip(p=0.2),
                transforms.RandomRotation(degrees=15, fill=(255, 255, 255)),
                transforms.RandomAffine(
                    degrees=0, translate=(0.06, 0.06), shear=5, fill=(255, 255, 255)
                ),
                transforms.ColorJitter(
                    brightness=0.30, contrast=0.30, saturation=0.15, hue=0.0
                ),
                transforms.RandomApply(
                    [transforms.GaussianBlur(kernel_size=3, sigma=(0.1, 1.2))],
                    p=0.20,
                ),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=IMAGENET_NORMALIZATION_MEAN, std=IMAGENET_NORMALIZATION_STD
                ),
                transforms.RandomErasing(
                    p=0.15, scale=(0.02, 0.10), ratio=(0.3, 3.3), value=0.0
                ),
            ]
        )

    # --- 2. Pipeline Validasi, Uji, dan Prediksi API (Deterministik / Tanpa Acak) ---
    # Menggunakan LetterboxImagePadding (LongestMaxSize 224 + Pad putih 224x224) agar 100%
    # identik dengan pipeline validasi Albumentations di 03_train_mobilenetv3.ipynb (zero train/serve skew).
    return transforms.Compose(
        [
            LetterboxImagePadding(
                target_spatial_size=TARGET_IMAGE_INPUT_SIZE,
                padding_fill_color=(255, 255, 255),
            ),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_NORMALIZATION_MEAN, std=IMAGENET_NORMALIZATION_STD),
        ]
    )


def denormalize_tensor_to_numpy(
    normalized_image_tensor: torch.Tensor,
) -> np.ndarray:
    """Mengembalikan Tensor PyTorch yang sudah dinormalisasi menjadi gambar biasa [0..255].

    Dipakai untuk menampilkan kembali gambar di matplotlib/notebook agar warnanya normal.

    Args:
        normalized_image_tensor: Tensor berukuran [3, H, W] atau [1, 3, H, W].

    Returns:
        Array NumPy berukuran [H, W, 3] bertipe uint8 [0..255].
    """
    # --- 1. Lepas dari GPU & Hapus Dimensi Batch Jika Ada ---
    image_tensor: torch.Tensor = normalized_image_tensor.detach().cpu().clone()
    if image_tensor.dim() == 4:
        image_tensor = image_tensor.squeeze(0)

    # --- 2. Balikkan Rumus Normalisasi ImageNet ---
    # Normalisasi: (pixel - mean) / std  -->  Kebalikannya: tensor * std + mean
    mean_tensor: torch.Tensor = torch.tensor(IMAGENET_NORMALIZATION_MEAN).view(3, 1, 1)
    std_tensor: torch.Tensor = torch.tensor(IMAGENET_NORMALIZATION_STD).view(3, 1, 1)
    restored_tensor: torch.Tensor = torch.clamp(image_tensor * std_tensor + mean_tensor, 0.0, 1.0)

    # --- 3. Ubah Urutan Dimensi PyTorch [C, H, W] ke Format Gambar [H, W, C] ---
    rgb_array: np.ndarray = restored_tensor.permute(1, 2, 0).numpy()
    return (rgb_array * 255.0).astype(np.uint8)


def calculate_inverse_class_weights(
    train_dataset_directory: Path,
    class_weights_json_path: Optional[Path] = None,
) -> Tuple[torch.FloatTensor, Dict[str, int]]:
    """Menghitung atau memuat bobot penyeimbang kelas agar kelas yang fotonya sedikit tetap diperhatikan.

    Rumus: bobot_kelas = total_foto / (jumlah_kelas * jumlah_foto_kelas_tersebut).

    Args:
        train_dataset_directory: Path ke folder 'ml/data/processed/train'.
        class_weights_json_path: Path opsional file JSON penyimpan bobot agar selalu konsisten.

    Returns:
        Tuple berisi (tensor_bobot_kelas, dictionary_jumlah_foto_per_kelas).
    """
    # --- 1. Muat dari JSON Jika Sudah Pernah Dihitung Sebelumnya ---
    if class_weights_json_path is not None and class_weights_json_path.exists():
        stored_data: Dict[str, Any] = json.loads(class_weights_json_path.read_text(encoding="utf-8"))
        weights_map: Dict[str, float] = stored_data.get("weights", {})
        ordered_weights: List[float] = [float(weights_map[name]) for name in sorted(weights_map)]
        return torch.tensor(ordered_weights, dtype=torch.float32), stored_data.get("class_sample_counts", {})

    # --- 2. Hitung Jumlah Foto per Folder Kelas ---
    class_counts: Dict[str, int] = {
        folder.name: sum(1 for item in folder.iterdir() if item.is_file())
        for folder in sorted(train_dataset_directory.iterdir())
        if folder.is_dir()
    }
    total_samples: int = sum(class_counts.values())
    total_classes: int = len(class_counts)

    # --- 3. Hitung Bobot Terbalik (Kelas Sedikit -> Bobot Lebih Besar) ---
    weights_dict: Dict[str, float] = {}
    weights_list: List[float] = []
    for class_name in sorted(class_counts):
        sample_count: int = class_counts[class_name]
        class_weight: float = total_samples / (total_classes * sample_count) if sample_count > 0 else 1.0
        weights_list.append(class_weight)
        weights_dict[class_name] = round(class_weight, 4)

    # --- 4. Simpan ke JSON Jika Path Disediakan ---
    if class_weights_json_path is not None:
        export_payload: Dict[str, Any] = {
            "metadata": {
                "description": "Inverse Class Frequency Weights calculated exclusively from Train Set (70%)",
                "formula": "weight_c = N_total / (K * N_c)",
                "total_train_samples": total_samples,
                "num_classes": total_classes,
            },
            "class_sample_counts": class_counts,
            "weights": weights_dict,
        }
        class_weights_json_path.write_text(json.dumps(export_payload, indent=2), encoding="utf-8")

    return torch.tensor(weights_list, dtype=torch.float32), class_counts


def create_weighted_sampler_for_training(
    train_image_folder_dataset: datasets.ImageFolder,
) -> WeightedRandomSampler:
    """Membuat pengambil sampel (sampler) yang lebih sering memilih kelas dengan jumlah foto sedikit.

    Args:
        train_image_folder_dataset: Dataset ImageFolder milik data latih.

    Returns:
        Objek WeightedRandomSampler siap pakai di DataLoader.
    """
    # --- Beri Peluang Ambil Lebih Besar untuk Kelas yang Fotonya Sedikit ---
    target_indices: List[int] = train_image_folder_dataset.targets
    class_counts: torch.Tensor = torch.bincount(torch.tensor(target_indices))
    per_class_weights: torch.Tensor = 1.0 / class_counts.float()
    sample_weights: torch.Tensor = per_class_weights[target_indices]

    return WeightedRandomSampler(
        weights=sample_weights,
        num_samples=len(sample_weights),
        replacement=True,
    )


def validate_dataset_classes_against_labels(
    dataset_class_names: List[str],
    labels_configuration_path: Path,
) -> None:
    """Memverifikasi urutan kelas ImageFolder cocok 100% dengan indeks idx_to_class di labels.json.

    Mencegah bug pemetaan indeks diam-diam (misal folder kelas hilang, salah eja, atau tidak urut)
    yang dapat mengacaukan klasifikasi komoditas dan perhitungan Freshness Score saat inferensi.

    Args:
        dataset_class_names: Daftar nama kelas terurut dari ImageFolder.classes.
        labels_configuration_path: Path ke berkas konfigurasi ml/data/labels.json.

    Raises:
        FileNotFoundError: Jika berkas labels.json tidak ditemukan.
        ValueError: Jika jumlah atau urutan nama kelas tidak cocok dengan idx_to_class di labels.json.
    """
    if not labels_configuration_path.exists():
        raise FileNotFoundError(
            f"Berkas konfigurasi label tidak ditemukan untuk validasi kelas: {labels_configuration_path}"
        )

    labels_payload: Dict[str, Any] = json.loads(
        labels_configuration_path.read_text(encoding="utf-8")
    )
    index_to_class_map: Dict[str, str] = labels_payload.get("idx_to_class", {})
    expected_class_names: List[str] = [
        index_to_class_map[str(class_index)]
        for class_index in sorted(int(key) for key in index_to_class_map.keys())
    ]

    if dataset_class_names != expected_class_names:
        raise ValueError(
            "Urutan atau daftar kelas ImageFolder tidak cocok dengan ml/data/labels.json! "
            f"Diharapkan ({len(expected_class_names)} kelas): {expected_class_names} | "
            f"Ditemukan ({len(dataset_class_names)} kelas): {dataset_class_names}"
        )


def build_soft_freshness_target_vector(
    number_of_classes: int,
    fresh_class_index: int,
    rotten_class_index: int,
    condition_stage: str,
    label_smoothing: float = 0.02,
) -> np.ndarray:
    """Membentuk vektor target probabilitas 20-kelas untuk Fresh (1.0), SemiFresh (0.5/0.5), atau Rotten (0.0).

    Dengan target SemiFresh = 0.5*Fresh_c + 0.5*Rotten_c pada head 20 kelas yang sama:
    - commodity_confidence = P(Fresh_c) + P(Rotten_c) tetap didorong mendekati 1.0 (yakin jenis bahannya).
    - freshness_score = P(Fresh_c) / (P(Fresh_c) + P(Rotten_c)) didorong tepat ke ~0.50 (zona tengah SemiFresh).
    """
    smoothing_val: float = float(np.clip(label_smoothing, 0.0, 0.25))
    base_fill: float = smoothing_val / float(number_of_classes)
    target_vector: np.ndarray = np.full(number_of_classes, base_fill, dtype=np.float32)
    active_mass: float = 1.0 - smoothing_val

    normalized_stage: str = condition_stage.strip().lower()
    if normalized_stage == "fresh":
        target_vector[fresh_class_index] += active_mass
    elif normalized_stage == "rotten":
        target_vector[rotten_class_index] += active_mass
    elif normalized_stage in ("semifresh", "semi_fresh", "half_fresh"):
        target_vector[fresh_class_index] += 0.5 * active_mass
        target_vector[rotten_class_index] += 0.5 * active_mass
    else:
        raise ValueError(f"Status kesegaran tidak dikenali untuk soft target: {condition_stage}")

    return target_vector


class SoftTargetFreshnessDataset(Dataset):
    """Dataset gabungan 20 kelas utama (train/) + kelas transisi (semi_fresh_train/) dengan soft-target [20]."""

    def __init__(
        self,
        main_train_directory: Path,
        labels_configuration_path: Path,
        transform_pipeline: transforms.Compose,
        semi_fresh_train_directory: Optional[Path] = None,
        label_smoothing: float = 0.02,
        randomize_alpha_background: bool = True,
    ) -> None:
        self.image_loader = StandardizedPilImageLoader(
            randomize_alpha_background=randomize_alpha_background
        )
        self.transform_pipeline = transform_pipeline

        main_folder_dataset = datasets.ImageFolder(root=str(main_train_directory))
        validate_dataset_classes_against_labels(
            dataset_class_names=main_folder_dataset.classes,
            labels_configuration_path=labels_configuration_path,
        )
        self.classes: List[str] = list(main_folder_dataset.classes)
        num_classes: int = len(self.classes)

        labels_payload: Dict[str, Any] = json.loads(
            labels_configuration_path.read_text(encoding="utf-8")
        )
        commodity_meta: Dict[str, Any] = labels_payload.get("commodity_metadata", {})

        self.samples_records: List[Tuple[str, np.ndarray, str]] = []
        self.targets: List[int] = []

        # 1. Tambahkan sampel 20 kelas utama (Fresh_* dan Rotten_*)
        for file_path_str, class_idx in main_folder_dataset.samples:
            class_name: str = self.classes[class_idx]
            stage_prefix, commodity_name = class_name.split("_", 1)
            meta_entry = commodity_meta[commodity_name]
            soft_vec = build_soft_freshness_target_vector(
                number_of_classes=num_classes,
                fresh_class_index=int(meta_entry["fresh_class_idx"]),
                rotten_class_index=int(meta_entry["rotten_class_idx"]),
                condition_stage=stage_prefix,
                label_smoothing=label_smoothing,
            )
            self.samples_records.append((file_path_str, soft_vec, class_name))
            self.targets.append(class_idx)

        # 2. Tambahkan sampel SemiFresh_* (0.5 Fresh + 0.5 Rotten) jika tersedia
        self.semi_fresh_sample_count: int = 0
        if semi_fresh_train_directory is not None and semi_fresh_train_directory.exists():
            allowed_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
            for sf_dir in sorted(semi_fresh_train_directory.iterdir()):
                if not sf_dir.is_dir() or not sf_dir.name.startswith("SemiFresh_"):
                    continue
                commodity_name = sf_dir.name.split("_", 1)[1]
                if commodity_name not in commodity_meta:
                    continue
                meta_entry = commodity_meta[commodity_name]
                fresh_idx = int(meta_entry["fresh_class_idx"])
                soft_vec = build_soft_freshness_target_vector(
                    number_of_classes=num_classes,
                    fresh_class_index=fresh_idx,
                    rotten_class_index=int(meta_entry["rotten_class_idx"]),
                    condition_stage="SemiFresh",
                    label_smoothing=label_smoothing,
                )
                for img_path in sorted(sf_dir.iterdir()):
                    if img_path.is_file() and img_path.suffix.lower() in allowed_exts:
                        self.samples_records.append((str(img_path), soft_vec, sf_dir.name))
                        self.targets.append(fresh_idx)
                        self.semi_fresh_sample_count += 1

    def __len__(self) -> int:
        return len(self.samples_records)

    def __getitem__(self, sample_index: int) -> Tuple[torch.Tensor, torch.Tensor]:
        file_path_str, soft_target_array, _ = self.samples_records[sample_index]
        pil_image = self.image_loader(file_path_str)
        image_tensor: torch.Tensor = self.transform_pipeline(pil_image)
        return image_tensor, torch.from_numpy(soft_target_array.copy())


def create_domain_aware_weighted_sampler(
    sample_records: List[Tuple[str, Any, str]],
    realworld_boost_factor: float = 1.4,
) -> WeightedRandomSampler:
    """Menyeimbangkan frekuensi kelas sekaligus memberi bobot ekstra pada foto dunia nyata (realworld/agrifresh)."""
    group_counts = Counter(group_name for _, _, group_name in sample_records)
    weights_list: List[float] = []
    for file_path_str, _, group_name in sample_records:
        base_weight: float = 1.0 / float(max(1, group_counts[group_name]))
        lower_filename: str = Path(file_path_str).name.lower()
        if lower_filename.startswith(("realworld_", "agrifresh_")):
            base_weight *= realworld_boost_factor
        weights_list.append(base_weight)

    return WeightedRandomSampler(
        weights=torch.tensor(weights_list, dtype=torch.double),
        num_samples=len(weights_list),
        replacement=True,
    )


def create_data_loaders(
    processed_dataset_root_directory: Path,
    batch_size: int = 32,
    number_of_workers: int = 2,
    use_weighted_sampler: bool = False,
    labels_configuration_path: Optional[Path] = None,
    include_semi_fresh_in_train: bool = False,
    label_smoothing: float = 0.02,
) -> Dict[str, DataLoader]:
    """Membuat DataLoader (keranjang batch foto) untuk partisi train, val, test, semi_fresh_val, dan semi_fresh_eval."""
    eval_image_loader = StandardizedPilImageLoader(randomize_alpha_background=False)
    train_image_loader = StandardizedPilImageLoader(randomize_alpha_background=True)
    data_loaders: Dict[str, DataLoader] = {}
    resolved_labels_path: Path = (
        labels_configuration_path or processed_dataset_root_directory.parent / "labels.json"
    )

    for partition_name in ["train", "val", "test", "semi_fresh_val", "semi_fresh_eval"]:
        partition_dir: Path = processed_dataset_root_directory / partition_name
        if not partition_dir.exists():
            continue

        is_train_split: bool = partition_name == "train"

        # Mode Soft-Target Training: gabungkan train/ + semi_fresh_train/ untuk memperbaiki median SemiFresh
        if is_train_split and include_semi_fresh_in_train and resolved_labels_path.exists():
            semi_fresh_train_dir: Path = processed_dataset_root_directory / "semi_fresh_train"
            soft_dataset = SoftTargetFreshnessDataset(
                main_train_directory=partition_dir,
                labels_configuration_path=resolved_labels_path,
                transform_pipeline=get_image_transform_pipeline("train"),
                semi_fresh_train_directory=semi_fresh_train_dir,
                label_smoothing=label_smoothing,
                randomize_alpha_background=True,
            )
            sampler = (
                create_domain_aware_weighted_sampler(soft_dataset.samples_records)
                if use_weighted_sampler
                else None
            )
            data_loaders["train"] = DataLoader(
                dataset=soft_dataset,
                batch_size=batch_size,
                shuffle=sampler is None,
                sampler=sampler,
                num_workers=number_of_workers,
                pin_memory=torch.cuda.is_available(),
            )
            continue

        folder_dataset = datasets.ImageFolder(
            root=str(partition_dir),
            transform=get_image_transform_pipeline("train" if is_train_split else "val"),
            loader=train_image_loader if is_train_split else eval_image_loader,
        )

        if partition_name in ("train", "val", "test") and resolved_labels_path.exists():
            validate_dataset_classes_against_labels(
                dataset_class_names=folder_dataset.classes,
                labels_configuration_path=resolved_labels_path,
            )

        if is_train_split and use_weighted_sampler:
            hard_records = [
                (path_str, idx, folder_dataset.classes[idx])
                for path_str, idx in folder_dataset.samples
            ]
            sampler = create_domain_aware_weighted_sampler(hard_records)
        else:
            sampler = None

        data_loaders[partition_name] = DataLoader(
            dataset=folder_dataset,
            batch_size=batch_size,
            shuffle=is_train_split and sampler is None,
            sampler=sampler,
            num_workers=number_of_workers,
            pin_memory=torch.cuda.is_available(),
        )

    return data_loaders


def preprocess_single_image(raw_image_bytes: bytes) -> torch.Tensor:
    """Mengubah 1 foto mentah dari API menjadi Tensor siap prediksi [1, 3, 224, 224].

    Args:
        raw_image_bytes: Byte mentah foto dari unggahan HTTP multipart/form-data.

    Returns:
        Tensor PyTorch berukuran [1, 3, 224, 224] yang sudah dinormalisasi ImageNet.
    """
    # --- 1. Luruskan Foto & Pastikan 3 Channel RGB ---
    rgb_image: Image.Image = load_and_standardize_image(raw_image_bytes)

    # --- 2. Resize, CenterCrop, Ubah ke Tensor, dan Normalisasi ---
    inference_pipeline = get_image_transform_pipeline("inference")
    image_tensor: torch.Tensor = inference_pipeline(rgb_image)

    # --- 3. Tambah Dimensi Batch di Depan: [3, 224, 224] -> [1, 3, 224, 224] ---
    # PyTorch selalu mengharapkan input berbentuk sekumpulan foto (batch), walau isinya cuma 1 foto.
    return image_tensor.unsqueeze(0)


# --- Re-export Fitur Tabular (Backward Compatibility) ---
# Menjaga agar kode lama yang mengimpor fitur tabular dari file ini tetap berjalan.
from ml.src.tabular_preprocess import (
    IDEAL_STORAGE_TEMPERATURE_CELSIUS,
    engineer_shelflife_features,
)
