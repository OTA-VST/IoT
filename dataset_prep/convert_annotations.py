"""
Scenario 4 – Annotation tool export → ImageFolder.

Converts annotation exports from CVAT (XML) or LabelImg (CSV/txt manifest)
into the torchvision ImageFolder structure expected by train_sample.py.

Supported input formats:
  --format cvat_xml   : CVAT image-classification XML export
  --format labelimg   : Tab/comma-separated manifest  image_path<TAB>class_name
  --format flat_csv   : CSV with columns: filepath, label

Output:
  dataset/
    all/            ← all labelled images (copied/symlinked)
      OK/
      scratch/
      dent/
      stain/

Then run split_dataset.py to create train/val/test splits.

Usage:
  # CVAT XML
  python convert_annotations.py --format cvat_xml --input annotations.xml --images_dir ./raw_images

  # Tab-separated manifest
  python convert_annotations.py --format labelimg --input manifest.txt

  # Flat CSV
  python convert_annotations.py --format flat_csv --input labels.csv
"""

import argparse
import csv
import logging
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from config import CLASS_NAMES, DATASET_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def _copy_image(src: Path, label: str, output_dir: Path) -> bool:
    """Copy *src* into output_dir/<label>/. Returns True on success."""
    label = label.strip()
    if label not in CLASS_NAMES:
        logger.warning("Unknown class '%s' for %s - skipping", label, src.name)
        return False
    dest_dir = output_dir / label
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    # Avoid duplicate names
    if dest.exists():
        stem, suffix = src.stem, src.suffix
        dest = dest_dir / f"{stem}_{src.parent.name}{suffix}"
    shutil.copy2(src, dest)
    return True


# ---------------------------------------------------------------------------
# CVAT XML (image-classification task export)
# ---------------------------------------------------------------------------

def _convert_cvat_xml(xml_path: Path, images_dir: Path, output_dir: Path) -> int:
    """
    CVAT XML image-classification export schema (simplified):
      <annotations>
        <image name="img001.jpg" ...>
          <tag label="scratch" .../>
        </image>
        ...
      </annotations>
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()

    copied = 0
    for image_elem in root.findall("image"):
        name: str = image_elem.get("name", "")
        tag_elem = image_elem.find("tag")
        if tag_elem is None:
            logger.debug("No tag for %s - skipping", name)
            continue
        label: str = tag_elem.get("label", "")
        src = images_dir / name
        if not src.is_file():
            # Try recursive search
            candidates = list(images_dir.rglob(name))
            if not candidates:
                logger.warning("Image not found: %s", name)
                continue
            src = candidates[0]
        if _copy_image(src, label, output_dir):
            copied += 1

    return copied


# ---------------------------------------------------------------------------
# LabelImg / tab-separated manifest
# ---------------------------------------------------------------------------

def _convert_labelimg(manifest_path: Path, output_dir: Path) -> int:
    """
    Each line:  <image_path>\\t<class_name>
    or:         <image_path>,<class_name>
    """
    copied = 0
    with manifest_path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            sep = "\t" if "\t" in line else ","
            parts = line.split(sep, 1)
            if len(parts) != 2:
                logger.warning("Unexpected line format: %s", line)
                continue
            image_path, label = parts
            src = Path(image_path.strip())
            if not src.is_file():
                logger.warning("Image not found: %s", src)
                continue
            if _copy_image(src, label.strip(), output_dir):
                copied += 1
    return copied


# ---------------------------------------------------------------------------
# Flat CSV  (filepath, label)
# ---------------------------------------------------------------------------

def _convert_flat_csv(csv_path: Path, output_dir: Path) -> int:
    copied = 0
    with csv_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        # Accept flexible column names
        fp_col = next(
            (c for c in reader.fieldnames or [] if c.lower() in ("filepath", "path", "image", "filename")),
            None,
        )
        lbl_col = next(
            (c for c in reader.fieldnames or [] if c.lower() in ("label", "class", "class_name", "category")),
            None,
        )
        if not fp_col or not lbl_col:
            raise ValueError(
                f"CSV must have filepath and label columns. Found: {reader.fieldnames}"
            )
        for row in reader:
            src = Path(row[fp_col].strip())
            label = row[lbl_col].strip()
            if not src.is_file():
                logger.warning("Image not found: %s", src)
                continue
            if _copy_image(src, label, output_dir):
                copied += 1
    return copied


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    p = argparse.ArgumentParser(description="Convert annotations to ImageFolder")
    p.add_argument("--format", required=True, choices=["cvat_xml", "labelimg", "flat_csv"])
    p.add_argument("--input", required=True, help="Annotation file path")
    p.add_argument("--images_dir", default=".",
                   help="Root directory containing source images (cvat_xml only)")
    p.add_argument("--output_dir", default=str(Path(DATASET_DIR) / "all"),
                   help="Destination ImageFolder root (default: dataset/all/)")
    args = p.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    input_path = Path(args.input)
    if not input_path.is_file():
        p.error(f"Input file not found: {input_path}")

    if args.format == "cvat_xml":
        count = _convert_cvat_xml(input_path, Path(args.images_dir), output_dir)
    elif args.format == "labelimg":
        count = _convert_labelimg(input_path, output_dir)
    else:
        count = _convert_flat_csv(input_path, output_dir)

    logger.info("Converted %d images -> %s", count, output_dir)

    # Print class counts
    for cls in CLASS_NAMES:
        n = len(list((output_dir / cls).glob("*"))) if (output_dir / cls).exists() else 0
        logger.info("  %-12s : %d", cls, n)

    logger.info("Next step: run  python split_dataset.py --input_dir %s", output_dir)


if __name__ == "__main__":
    main()
