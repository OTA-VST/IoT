"""
Sample fine-tuning script for the EfficientNet-B0 inspection classifier.

Usage:
    python train_sample.py \\
        --data_dir  ./dataset \\
        --output    weights/efficientnet_b0_inspection.pth \\
        --epochs    20 \\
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
"""

import argparse
import logging
from pathlib import Path

import torch
import torch.nn as nn
from torch.optim import Adam
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader
from torchvision import datasets, transforms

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

    for epoch in range(1, args.epochs + 1):
        # ---- train ----
        model.train()
        train_loss = correct = total = 0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            loss = criterion(model(images), labels)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * images.size(0)
            preds = model(images).argmax(dim=1)
            correct += (preds == labels).sum().item()
            total += images.size(0)

        scheduler.step()
        train_acc = correct / total

        # ---- validate ----
        model.eval()
        val_correct = val_total = 0
        with torch.no_grad():
            for images, labels in val_loader:
                images, labels = images.to(device), labels.to(device)
                preds = model(images).argmax(dim=1)
                val_correct += (preds == labels).sum().item()
                val_total += images.size(0)

        val_acc = val_correct / val_total
        logger.info(
            "Epoch %3d/%d  train_loss=%.4f  train_acc=%.4f  val_acc=%.4f",
            epoch, args.epochs,
            train_loss / total,
            train_acc,
            val_acc,
        )

        if val_acc > best_val_acc:
            best_val_acc = val_acc
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            torch.save(model.state_dict(), output_path)
            logger.info("  ✓ Saved best model (val_acc=%.4f) to %s", val_acc, output_path)

    logger.info("Training complete. Best val_acc=%.4f", best_val_acc)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fine-tune EfficientNet-B0 for product inspection")
    p.add_argument("--data_dir", required=True, help="Root of ImageFolder dataset")
    p.add_argument("--output", default="weights/efficientnet_b0_inspection.pth")
    p.add_argument("--epochs", type=int, default=20)
    p.add_argument("--batch_size", type=int, default=32)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--workers", type=int, default=4)
    return p.parse_args()


if __name__ == "__main__":
    train(_parse_args())
