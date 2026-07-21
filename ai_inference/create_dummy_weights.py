"""
Create a randomly-initialized EfficientNet-B0 weight file for development / CI.

The saved state_dict has the same architecture as the production model
(4-class head: OK / scratch / dent / stain) but with RANDOM weights.
Do NOT use these weights for real inspection – fine-tune with actual data.

Usage:
    python ai_inference/create_dummy_weights.py
    # -> ai_inference/weights/efficientnet_b0_inspection.pth
"""

import sys
from pathlib import Path

# Allow running from repo root or from ai_inference/
sys.path.insert(0, str(Path(__file__).parent))

import torch
from model import build_model

WEIGHTS_DIR = Path(__file__).parent / "weights"
OUT_PATH = WEIGHTS_DIR / "efficientnet_b0_inspection.pth"
NUM_CLASSES = 4


def main() -> None:
    WEIGHTS_DIR.mkdir(exist_ok=True)
    print(f"Building EfficientNet-B0 ({NUM_CLASSES} classes) with random weights...")
    model = build_model(num_classes=NUM_CLASSES, pretrained=False)
    torch.save(model.state_dict(), OUT_PATH)
    size_mb = OUT_PATH.stat().st_size / (1024 * 1024)
    print(f"Saved: {OUT_PATH}  ({size_mb:.1f} MB)")
    print("NOTE: These are RANDOM weights for dev/CI only. Fine-tune before production.")


if __name__ == "__main__":
    main()
