"""
Fine-tuning script for the EfficientNet-B0 inspection classifier.

Usage:
    python train_sample.py \\
        --data_dir  ./dataset \\
        --output    weights/efficientnet_b0_inspection.pth \\
        --epochs    30 \\
        --batch_size 32

Dataset directory layout expected by torchvision.datasets.ImageFolder:

    dataset/
      train/
        OK/      (good products)
        scratch/ (surface scratches)
        dent/    (dents)
        stain/   (stains / contamination)
      val/
        OK/
        scratch/
        dent/
        stain/

Improvements over the original:
  - Fixed double forward-pass bug (predictions now use saved logits)
  - Early stopping (--patience; default 5)
  - Per-class accuracy in final report
  - Saves training metadata to <output>.json (class names, best val_acc, epoch)
"""

import argparse
import json
import logging
from collections import defaultdict
from pathlib import Path

import torch
import torch.nn as nn
from torch.optim import Adam
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader
from torchvision import datasets, transforms

from mlflow_logger import end_run, log_epoch, log_model, start_run
from model import build_model

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# Augmentation for training
_TRAIN_TRANSFORM = transforms.Compose(
    [
        transforms.RandomResizedCrop(224, scale=(0.7, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.2),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ]
)

_VAL_TRANSFORM = transforms.Compose(
    [
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ]
)


def train(args: argparse.Namespace) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    logger.info("Training on device: %s", device)

    train_dataset = datasets.ImageFolder(
        root=str(Path(args.data_dir) / "train"),
        transform=_TRAIN_TRANSFORM,
    )
    val_dataset = datasets.ImageFolder(
        root=str(Path(args.data_dir) / "val"),
        transform=_VAL_TRANSFORM,
    )

    num_classes = len(train_dataset.classes)
    logger.info("Classes (%d): %s", num_classes, train_dataset.classes)

    train_loader = DataLoader(
        train_dataset, batch_size=args.batch_size, shuffle=True,
        num_workers=args.workers, pin_memory=True,
    )
    val_loader = DataLoader(
        val_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True,
    )

    model = build_model(num_classes, pretrained=True).to(device)

    criterion = nn.CrossEntropyLoss()
    optimizer = Adam(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = CosineAnnealingLR(optimizer, T_max=args.epochs)

    best_val_acc = 0.0
    epochs_no_improve = 0
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # MLflow run
    _run_id, _mlflow = start_run({
        "epochs": args.epochs, "batch_size": args.batch_size,
        "lr": args.lr, "patience": args.patience,
        "num_classes": num_classes, "classes": ",".join(train_dataset.classes),
    })

    epoch = 1
    for epoch in range(1, args.epochs + 1):
        # ---- train ----
        model.train()
        train_loss = correct = total = 0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            logits = model(images)                   # single forward pass
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * images.size(0)
            preds = logits.argmax(dim=1)             # reuse logits (no re-forward)
            correct += (preds == labels).sum().item()
            total += images.size(0)

        scheduler.step()
        train_acc = correct / total

        # ---- validate ----
        model.eval()
        val_correct = val_total = 0
        # Per-class tracking
        class_correct: dict[int, int] = defaultdict(int)
        class_total: dict[int, int] = defaultdict(int)
        with torch.no_grad():
            for images, labels in val_loader:
                images, labels = images.to(device), labels.to(device)
                preds = model(images).argmax(dim=1)
                val_correct += (preds == labels).sum().item()
                val_total += images.size(0)
                for lbl, pred in zip(labels.cpu().tolist(), preds.cpu().tolist()):
                    class_total[lbl] += 1
                    if lbl == pred:
                        class_correct[lbl] += 1

        val_acc = val_correct / val_total
        epoch_loss = train_loss / total
        logger.info(
            "Epoch %3d/%d  train_loss=%.4f  train_acc=%.4f  val_acc=%.4f",
            epoch, args.epochs, epoch_loss, train_acc, val_acc,
        )
        log_epoch(_mlflow, epoch, {
            "train_loss": epoch_loss, "train_acc": train_acc, "val_acc": val_acc,
        })

        if val_acc > best_val_acc:
            best_val_acc = val_acc
            epochs_no_improve = 0
            torch.save(model.state_dict(), output_path)
            logger.info("  Saved best model (val_acc=%.4f) -> %s", val_acc, output_path)
        else:
            epochs_no_improve += 1
            if args.patience > 0 and epochs_no_improve >= args.patience:
                logger.info(
                    "Early stopping: no improvement for %d epochs", args.patience
                )
                break

    # ---- final per-class accuracy ----
    logger.info("Training complete. Best val_acc=%.4f", best_val_acc)
    for idx, cls_name in enumerate(train_dataset.classes):
        n = class_total.get(idx, 0)
        c = class_correct.get(idx, 0)
        logger.info("  class %-10s  acc=%.4f  (%d/%d)", cls_name, c / n if n else 0.0, c, n)

    # ---- save metadata ----
    meta_path = output_path.with_suffix(".json")
    meta = {
        "classes": train_dataset.classes,
        "num_classes": num_classes,
        "best_val_acc": round(best_val_acc, 6),
        "epochs_trained": epoch,
        "model_path": str(output_path),
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    logger.info("Metadata saved -> %s", meta_path)

    # ---- MLflow: log artifact + end run ----
    log_model(_mlflow, str(output_path), {"best_val_acc": best_val_acc, "epochs_trained": epoch})
    end_run(_mlflow)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fine-tune EfficientNet-B0 for product inspection")
    p.add_argument("--data_dir", required=True, help="Root of ImageFolder dataset")
    p.add_argument("--output", default="weights/efficientnet_b0_inspection.pth")
    p.add_argument("--epochs", type=int, default=30)
    p.add_argument("--batch_size", type=int, default=32)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--patience", type=int, default=5,
                   help="Early stopping patience (0 = disabled)")
    return p.parse_args()


if __name__ == "__main__":
    train(_parse_args())
