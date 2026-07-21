"""
Offline augmentation to balance minority (NG) classes.

Reads images from dataset/all/<class>/ and generates augmented variants
until each class reaches AUG_TARGET_COUNT images.
Augmented files are saved alongside originals (suffix: _aug<N>).

Typical use case: "OK" class has 1000 images but "dent" only has 80 –
run this to bring all NG classes up to target count before splitting.

Usage:
  python augment_offline.py
  python augment_offline.py --target 1000 --classes scratch dent stain
"""

import argparse
import logging
import random
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter
from torchvision import transforms

from config import AUG_TARGET_COUNT, CLASS_NAMES, DATASET_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}

# ---------------------------------------------------------------------------
# Augmentation pipeline (applied randomly; stronger than training-time aug
# because we want diverse saved variants)
# ---------------------------------------------------------------------------
_AUGMENT = transforms.Compose(
    [
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomVerticalFlip(p=0.5),
        transforms.RandomRotation(degrees=30),
        transforms.RandomResizedCrop(224, scale=(0.6, 1.0)),
        transforms.ColorJitter(brightness=0.4, contrast=0.4, saturation=0.3, hue=0.1),
        transforms.RandomAffine(degrees=0, translate=(0.1, 0.1), shear=10),
        transforms.Resize((224, 224)),
    ]
)


def _load_images(cls_dir: Path) -> list[Path]:
    return [
        f for f in sorted(cls_dir.iterdir())
        if f.suffix.lower() in _IMAGE_EXTENSIONS and "_aug" not in f.stem
    ]


def augment_class(cls_dir: Path, target: int, seed: int) -> int:
    """Generate augmented images for *cls_dir* until count reaches *target*."""
    originals = _load_images(cls_dir)
    if not originals:
        logger.warning("No images in %s", cls_dir)
        return 0

    existing = len(list(cls_dir.glob("*.jpg")) + list(cls_dir.glob("*.png")))
    needed = max(0, target - existing)
    if needed == 0:
        logger.info("%-12s already has %d images (>= target %d) - skip",
                    cls_dir.name, existing, target)
        return 0

    logger.info("%-12s : %d -> %d  (generating %d augmented images)",
                cls_dir.name, existing, target, needed)

    random.seed(seed)
    generated = 0
    aug_index = 1

    while generated < needed:
        src_path = random.choice(originals)
        try:
            img = Image.open(src_path).convert("RGB")
            aug_img = _AUGMENT(img)

            out_name = f"{src_path.stem}_aug{aug_index:04d}.jpg"
            out_path = cls_dir / out_name
            aug_img.save(out_path, format="JPEG", quality=90)

            generated += 1
            aug_index += 1

        except Exception as exc:
            logger.warning("Failed to augment %s: %s", src_path.name, exc)

    return generated


def run(target: int, classes: list[str], input_dir: Path, seed: int) -> None:
    total_generated = 0
    for cls in classes:
        cls_dir = input_dir / cls
        if not cls_dir.is_dir():
            logger.warning("Directory not found: %s - skipping", cls_dir)
            continue
        total_generated += augment_class(cls_dir, target, seed)

    logger.info("Augmentation complete. Generated %d new images.", total_generated)
    logger.info(
        "Next step: run  python split_dataset.py --input_dir %s", input_dir
    )


def _parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Offline augmentation for minority classes")
    p.add_argument("--target", type=int, default=AUG_TARGET_COUNT,
                   help="Target number of images per class")
    p.add_argument("--classes", nargs="+", default=CLASS_NAMES[1:],
                   help="Classes to augment (default: all NG classes)")
    p.add_argument("--input_dir", default=str(Path(DATASET_DIR) / "all"),
                   help="ImageFolder root containing class subdirectories")
    p.add_argument("--seed", type=int, default=42)
    return p.parse_args()


if __name__ == "__main__":
    args = _parse()
    run(args.target, args.classes, Path(args.input_dir), args.seed)
