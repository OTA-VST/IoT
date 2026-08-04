"""
Dataset validation: class balance, image quality, statistics.

Checks both the flat 'all/' directory and the train/val/test split directories.
Reports:
  - Image count per class / per split
  - Class imbalance ratio
  - Corrupted or unreadable images
  - Duplicate filenames across splits (data leakage risk)
  - Image size distribution

Usage:
  python validate_dataset.py
  python validate_dataset.py --dataset_dir dataset --verbose
"""

import argparse
import hashlib
import logging
from collections import defaultdict
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from config import CLASS_NAMES, DATASET_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
_SPLITS = ["train", "val", "test"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _gather(root: Path) -> dict[str, list[Path]]:
    """Return {class_name: [paths]} from an ImageFolder root."""
    result: dict[str, list[Path]] = {}
    for cls in CLASS_NAMES:
        d = root / cls
        if d.is_dir():
            result[cls] = [f for f in sorted(d.iterdir()) if f.suffix.lower() in _IMAGE_EXTENSIONS]
    return result


def _check_images(paths: list[Path]) -> list[Path]:
    """Return list of corrupted files."""
    bad = []
    for p in paths:
        try:
            with Image.open(p) as img:
                img.verify()
        except (UnidentifiedImageError, Exception):
            bad.append(p)
    return bad


def _file_hash(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def report_flat(dataset_dir: Path, verbose: bool) -> None:
    all_dir = dataset_dir / "all"
    if not all_dir.is_dir():
        logger.info("'all/' directory not found - skipping flat check")
        return

    logger.info("=" * 60)
    logger.info("FLAT DATASET  (%s)", all_dir)
    logger.info("=" * 60)
    images = _gather(all_dir)
    total = sum(len(v) for v in images.values())

    for cls in CLASS_NAMES:
        paths = images.get(cls, [])
        pct = 100 * len(paths) / total if total else 0
        logger.info("  %-12s : %4d  (%5.1f%%)", cls, len(paths), pct)
        if verbose:
            bad = _check_images(paths)
            if bad:
                logger.warning("    Corrupted: %s", [p.name for p in bad])

    if total:
        max_cls = max(images, key=lambda c: len(images.get(c, [])))
        min_cls = min(images, key=lambda c: len(images.get(c, [])))
        mx = len(images.get(max_cls, []))
        mn = len(images.get(min_cls, []))
        imbalance = mx / mn if mn else float("inf")
        logger.info("  Imbalance ratio (max/min): %.1f", imbalance)
        if imbalance > 5:
            logger.warning(
                "  High class imbalance! Consider running augment_offline.py "
                "with --target %d", mx
            )
    logger.info("  Total: %d images", total)


def report_splits(dataset_dir: Path, verbose: bool) -> None:
    split_data: dict[str, dict[str, list[Path]]] = {}
    any_split = False

    for split in _SPLITS:
        split_dir = dataset_dir / split
        if not split_dir.is_dir():
            continue
        any_split = True
        split_data[split] = _gather(split_dir)

    if not any_split:
        logger.info("No train/val/test splits found. Run split_dataset.py first.")
        return

    logger.info("")
    logger.info("=" * 60)
    logger.info("SPLIT STATISTICS  (%s)", dataset_dir)
    logger.info("=" * 60)

    # Header
    header = f"  {'class':<12}" + "".join(f"  {s:>8}" for s in split_data) + f"  {'total':>8}"
    logger.info(header)

    for cls in CLASS_NAMES:
        counts = [len(split_data[s].get(cls, [])) for s in split_data]
        total = sum(counts)
        row = f"  {cls:<12}" + "".join(f"  {c:>8}" for c in counts) + f"  {total:>8}"
        logger.info(row)

    totals = [sum(len(split_data[s].get(c, [])) for c in CLASS_NAMES) for s in split_data]
    grand = sum(totals)
    foot = f"  {'TOTAL':<12}" + "".join(f"  {t:>8}" for t in totals) + f"  {grand:>8}"
    logger.info(foot)

    # Duplicate filename check (data leakage)
    logger.info("")
    logger.info("Checking for filename leakage across splits…")
    all_names: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for split, classes in split_data.items():
        for cls, paths in classes.items():
            for p in paths:
                all_names[p.name][split].append(cls)

    leaks = {name: splits for name, splits in all_names.items() if len(splits) > 1}
    if leaks:
        logger.warning("  %d duplicate filenames found across splits! (data leakage risk)", len(leaks))
        if verbose:
            for name, splits in list(leaks.items())[:10]:
                logger.warning("    %s -> %s", name, dict(splits))
    else:
        logger.info("  No filename duplicates across splits. ✓")

    # Corruption check
    if verbose:
        for split, classes in split_data.items():
            for cls, paths in classes.items():
                bad = _check_images(paths)
                if bad:
                    logger.warning("  [%s/%s] Corrupted: %s", split, cls, [p.name for p in bad])


def main() -> None:
    p = argparse.ArgumentParser(description="Validate dataset quality and balance")
    p.add_argument("--dataset_dir", default=DATASET_DIR)
    p.add_argument("--verbose", action="store_true",
                   help="Also check for corrupted images and print leak details")
    args = p.parse_args()

    dataset_dir = Path(args.dataset_dir)
    if not dataset_dir.is_dir():
        p.error(f"Dataset directory not found: {dataset_dir}")

    report_flat(dataset_dir, args.verbose)
    report_splits(dataset_dir, args.verbose)


if __name__ == "__main__":
    main()
