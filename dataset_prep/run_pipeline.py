"""
Dataset & Training Pipeline Runner.

Executes the full dataset preparation and model fine-tuning workflow
in a single command.  Each step can be individually skipped.

Steps (in order):
  1. collect   - Collect raw frames from Kafka -> raw_images/
  2. convert   - Convert annotations (CVAT XML / LabelImg / CSV) -> dataset/all/
  3. augment   - Offline augmentation for minority NG classes
  4. split     - Stratified train / val / test split
  5. validate  - Class balance, leakage and corruption check
  6. train     - Fine-tune EfficientNet-B0

Usage examples:

  # Full pipeline (requires Kafka, annotation file, and GPU recommended)
  python run_pipeline.py
      --collect_max_frames 2000
      --convert_format cvat_xml --convert_input annotations.xml
      --train_epochs 20

  # Skip collection (already have raw_images/) and go from convert onward
  python run_pipeline.py --skip collect
      --convert_format labelimg --convert_input manifest.txt

  # Only split + validate (images already annotated and in dataset/all/)
  python run_pipeline.py --only split validate

  # Only validate an existing split dataset
  python run_pipeline.py --only validate --verbose

  # Full pipeline minus training
  python run_pipeline.py --skip train
      --convert_format flat_csv --convert_input labels.csv
"""

import argparse
import logging
import subprocess
import sys
import time
from pathlib import Path

from config import (
    AUG_TARGET_COUNT,
    CLASS_NAMES,
    COLLECT_FRAME_INTERVAL_S,
    COLLECT_MAX_FRAMES,
    DATASET_DIR,
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_TOPIC,
    RAW_DIR,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

_STEP_NAMES = ["collect", "convert", "augment", "split", "validate", "train"]

_TRAIN_SCRIPT = str(
    Path(__file__).resolve().parent.parent / "ai_inference" / "train_sample.py"
)


# ---------------------------------------------------------------------------
# Step runners
# ---------------------------------------------------------------------------

def _run_collect(args: argparse.Namespace) -> None:
    """Import and run collect_from_kafka.run()."""
    from collect_from_kafka import run as collect_run
    collect_run(
        max_frames=args.collect_max_frames,
        interval_s=args.collect_interval,
        output_dir=args.collect_output_dir,
    )


def _run_convert(args: argparse.Namespace) -> None:
    """Import and run convert_annotations.main() equivalent."""
    from convert_annotations import (
        _convert_cvat_xml,
        _convert_flat_csv,
        _convert_labelimg,
        CLASS_NAMES as _CN,
    )
    from pathlib import Path as _P
    import logging as _l

    _log = _l.getLogger("convert_annotations")

    if not args.convert_input:
        raise ValueError(
            "--convert_input is required for the 'convert' step. "
            "Provide the path to your annotation file."
        )
    if not args.convert_format:
        raise ValueError("--convert_format is required for the 'convert' step.")

    input_path = _P(args.convert_input)
    output_dir = _P(args.convert_output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    fmt = args.convert_format
    if fmt == "cvat_xml":
        count = _convert_cvat_xml(input_path, _P(args.convert_images_dir), output_dir)
    elif fmt == "labelimg":
        count = _convert_labelimg(input_path, output_dir)
    else:
        count = _convert_flat_csv(input_path, output_dir)

    _log.info("Converted %d images -> %s", count, output_dir)
    for cls in _CN:
        n = len(list((output_dir / cls).glob("*"))) if (output_dir / cls).exists() else 0
        _log.info("  %-12s : %d", cls, n)


def _run_augment(args: argparse.Namespace) -> None:
    from augment_offline import run as aug_run
    aug_run(
        target=args.aug_target,
        classes=args.aug_classes,
        input_dir=Path(args.aug_input_dir),
        seed=args.seed,
    )


def _run_split(args: argparse.Namespace) -> None:
    from split_dataset import run as split_run
    split_run(
        input_dir=Path(args.split_input_dir),
        output_dir=Path(args.split_output_dir),
        seed=args.seed,
    )


def _run_validate(args: argparse.Namespace) -> None:
    from validate_dataset import report_flat, report_splits
    dataset_dir = Path(args.split_output_dir)
    if not dataset_dir.is_dir():
        logger.warning("Dataset dir '%s' not found - skipping validate", dataset_dir)
        return
    report_flat(dataset_dir, args.verbose)
    report_splits(dataset_dir, args.verbose)


def _run_train(args: argparse.Namespace) -> None:
    """Launch train_sample.py as a subprocess (keeps Spark/torch isolation)."""
    train_script = Path(args.train_script)
    if not train_script.is_file():
        raise FileNotFoundError(
            f"train_sample.py not found at '{train_script}'. "
            "Pass --train_script to override the path."
        )
    cmd = [
        sys.executable,
        str(train_script),
        "--data_dir", str(Path(args.split_output_dir).resolve()),
        "--output", str(args.train_output),
        "--epochs", str(args.train_epochs),
        "--batch_size", str(args.train_batch_size),
        "--lr", str(args.train_lr),
        "--workers", str(args.train_workers),
    ]
    logger.info("Launching: %s", " ".join(cmd))
    result = subprocess.run(cmd, check=False, cwd=str(train_script.parent))
    if result.returncode != 0:
        raise RuntimeError(f"train_sample.py exited with code {result.returncode}")


_STEP_FN = {
    "collect": _run_collect,
    "convert": _run_convert,
    "augment": _run_augment,
    "split": _run_split,
    "validate": _run_validate,
    "train": _run_train,
}


# ---------------------------------------------------------------------------
# Pipeline runner
# ---------------------------------------------------------------------------

def run_pipeline(steps: list[str], args: argparse.Namespace) -> None:
    total = len(steps)
    results: dict[str, str] = {}

    logger.info("")
    logger.info("+------------------------------------------+")
    logger.info("|  Dataset & Training Pipeline             |")
    logger.info("|  Steps: %-32s|", " -> ".join(steps))
    logger.info("+------------------------------------------+")

    for i, step in enumerate(steps, 1):
        logger.info("")
        logger.info("----  Step %d/%d: %s  ----", i, total, step.upper())
        t0 = time.monotonic()
        try:
            _STEP_FN[step](args)
            elapsed = time.monotonic() - t0
            results[step] = f"OK  {elapsed:.1f}s"
            logger.info("Step '%s' completed in %.1fs", step, elapsed)
        except KeyboardInterrupt:
            results[step] = "WARN  interrupted"
            logger.warning("Step '%s' interrupted by user.", step)
            break
        except Exception as exc:
            results[step] = f"FAIL  {exc}"
            logger.error("Step '%s' FAILED: %s", step, exc, exc_info=True)
            if not args.continue_on_error:
                logger.error("Aborting pipeline. Use --continue_on_error to skip failures.")
                break

    # Final summary
    logger.info("")
    logger.info("----  Pipeline Summary  ----------------------")
    for step in steps:
        status = results.get(step, "-  skipped/not reached")
        logger.info("  %-12s  %s", step, status)
    logger.info("---------------------------------------------")

    failed = [s for s, r in results.items() if r.startswith("FAIL")]
    if failed:
        sys.exit(1)


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def _parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Run the full dataset preparation and fine-tuning pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    # Step selection
    step_group = p.add_mutually_exclusive_group()
    step_group.add_argument(
        "--only", nargs="+", choices=_STEP_NAMES, metavar="STEP",
        help="Run only these steps (e.g. --only split validate)",
    )
    step_group.add_argument(
        "--skip", nargs="+", choices=_STEP_NAMES, metavar="STEP",
        help="Skip these steps (e.g. --skip collect train)",
    )

    p.add_argument("--continue_on_error", action="store_true",
                   help="Continue to next step even if current step fails")

    # ---- collect
    g = p.add_argument_group("collect")
    g.add_argument("--collect_max_frames", type=int, default=COLLECT_MAX_FRAMES)
    g.add_argument("--collect_interval", type=float, default=COLLECT_FRAME_INTERVAL_S)
    g.add_argument("--collect_output_dir", default=RAW_DIR)

    # ---- convert
    g = p.add_argument_group("convert")
    g.add_argument("--convert_format", choices=["cvat_xml", "labelimg", "flat_csv"],
                   help="Annotation format")
    g.add_argument("--convert_input", help="Annotation file path")
    g.add_argument("--convert_images_dir", default=".",
                   help="Source images root (cvat_xml only)")
    g.add_argument("--convert_output_dir",
                   default=str(Path(DATASET_DIR) / "all"))

    # ---- augment
    g = p.add_argument_group("augment")
    g.add_argument("--aug_target", type=int, default=AUG_TARGET_COUNT)
    g.add_argument("--aug_classes", nargs="+", default=CLASS_NAMES[1:])
    g.add_argument("--aug_input_dir", default=str(Path(DATASET_DIR) / "all"))

    # ---- split
    g = p.add_argument_group("split")
    g.add_argument("--split_input_dir", default=str(Path(DATASET_DIR) / "all"))
    g.add_argument("--split_output_dir", default=DATASET_DIR)
    g.add_argument("--seed", type=int, default=42)

    # ---- validate
    g = p.add_argument_group("validate")
    g.add_argument("--verbose", action="store_true",
                   help="Corruption and leakage detail checks")

    # ---- train
    g = p.add_argument_group("train")
    g.add_argument("--train_script", default=_TRAIN_SCRIPT)
    g.add_argument("--train_output",
                   default=str(Path(__file__).parent.parent / "ai_inference"
                               / "weights" / "efficientnet_b0_inspection.pth"))
    g.add_argument("--train_epochs", type=int, default=20)
    g.add_argument("--train_batch_size", type=int, default=32)
    g.add_argument("--train_lr", type=float, default=1e-4)
    g.add_argument("--train_workers", type=int, default=4)

    return p.parse_args()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    args = _parse()

    if args.only:
        steps = [s for s in _STEP_NAMES if s in args.only]
    elif args.skip:
        steps = [s for s in _STEP_NAMES if s not in args.skip]
    else:
        steps = list(_STEP_NAMES)

    if not steps:
        logger.error("No steps to run. Check --only / --skip arguments.")
        sys.exit(1)

    run_pipeline(steps, args)
