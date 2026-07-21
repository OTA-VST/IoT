"""
Scenario 1 & 2 – Labelled images → train / val / test split.

Takes a flat ImageFolder directory (all classes at the top level, no splits)
and creates the train/val/test structure expected by train_sample.py.

Input layout:
  dataset/all/
    OK/
    scratch/
    dent/
    stain/

Output layout:
  dataset/
    train/   OK/  scratch/  dent/  stain/
    val/     OK/  scratch/  dent/  stain/
    test/    OK/  scratch/  dent/  stain/

Splitting is stratified (per class) and deterministic (fixed random seed).

Usage:
  python split_dataset.py
  python split_dataset.py --input_dir dataset/all --output_dir dataset --seed 42
"""

import argparse
import logging
import random
import shutil
from collections import defaultdict
from pathlib import Path

from config import CLASS_NAMES, DATASET_DIR, TEST_RATIO, TRAIN_RATIO, VAL_RATIO

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def _collect_images(input_dir: Path) -> dict[str, list[Path]]:
    """Return {class_name: [image_path, ...]} for all classes found."""
    images: dict[str, list[Path]] = defaultdict(list)
    for cls in CLASS_NAMES:
        cls_dir = input_dir / cls
        if not cls_dir.is_dir():
            logger.warning("Class directory not found: %s", cls_dir)
            continue
        for f in sorted(cls_dir.iterdir()):
            if f.suffix.lower() in _IMAGE_EXTENSIONS:
                images[cls].append(f)
    return dict(images)


def _split_list(items: list, train_r: float, val_r: float) -> tuple[list, list, list]:
    """Split *items* into (train, val, test) with given ratios."""
    n = len(items)
    n_train = round(n * train_r)
    n_val = round(n * val_r)
    return items[:n_train], items[n_train: n_train + n_val], items[n_train + n_val:]


def run(input_dir: Path, output_dir: Path, seed: int) -> None:
    images = _collect_images(input_dir)
    if not images:
        raise ValueError(f"No images found in {input_dir}")

    total_by_split: dict[str, int] = defaultdict(int)

    for cls, paths in images.items():
        random.seed(seed)
        random.shuffle(paths)
        train_paths, val_paths, test_paths = _split_list(paths, TRAIN_RATIO, VAL_RATIO)

        for split_name, split_paths in (
            ("train", train_paths),
            ("val", val_paths),
            ("test", test_paths),
        ):
            dest_dir = output_dir / split_name / cls
            dest_dir.mkdir(parents=True, exist_ok=True)
            for src in split_paths:
                shutil.copy2(src, dest_dir / src.name)
            total_by_split[split_name] += len(split_paths)

        logger.info(
            "%-12s  total=%4d  train=%4d  val=%4d  test=%4d",
            cls,
            len(paths),
            len(train_paths),
            len(val_paths),
            len(test_paths),
        )

    logger.info(
        "Split complete -> %s  (train=%d  val=%d  test=%d)",
        output_dir,
        total_by_split["train"],
        total_by_split["val"],
        total_by_split["test"],
    )
    logger.info(
        "Next step: run  python ../ai_inference/train_sample.py --data_dir %s",
        output_dir,
    )


def _parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Stratified train/val/test split")
    p.add_argument("--input_dir", default=str(Path(DATASET_DIR) / "all"))
    p.add_argument("--output_dir", default=DATASET_DIR)
    p.add_argument("--seed", type=int, default=42)
    return p.parse_args()


if __name__ == "__main__":
    args = _parse()
    run(Path(args.input_dir), Path(args.output_dir), args.seed)
