"""
EfficientNet-B0 based product-inspection classifier.

Provides:
  - build_model()   – construct the network with a replaced head
  - load_model()    – load fine-tuned weights (falls back to ImageNet if missing)
  - predict()       – single-image inference; returns (class_index, confidence)
  - INFERENCE_TRANSFORM – torchvision preprocessing pipeline
"""

import logging
from pathlib import Path
from typing import Tuple

import torch
import torch.nn as nn
from torchvision import models, transforms

logger = logging.getLogger(__name__)

# ImageNet normalisation values used by torchvision pretrained models
_IMAGENET_MEAN = [0.485, 0.456, 0.406]
_IMAGENET_STD = [0.229, 0.224, 0.225]

INFERENCE_TRANSFORM = transforms.Compose(
    [
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=_IMAGENET_MEAN, std=_IMAGENET_STD),
    ]
)


def build_model(num_classes: int, pretrained: bool = True) -> nn.Module:
    """Return EfficientNet-B0 with the classifier head replaced for *num_classes*."""
    weights = (
        models.EfficientNet_B0_Weights.IMAGENET1K_V1 if pretrained else None
    )
    model = models.efficientnet_b0(weights=weights)
    in_features: int = model.classifier[1].in_features
    model.classifier[1] = nn.Linear(in_features, num_classes)
    return model


def load_model(
    model_path: str, num_classes: int, device: torch.device
) -> nn.Module:
    """
    Build the model and attempt to load fine-tuned weights from *model_path*.

    If the weight file does not exist the model is returned with ImageNet
    pretrained weights so that the service can still start up (useful during
    development / CI).
    """
    model = build_model(num_classes, pretrained=True)

    weight_file = Path(model_path)
    if weight_file.is_file():
        state_dict = torch.load(weight_file, map_location=device, weights_only=True)
        model.load_state_dict(state_dict)
        logger.info("Loaded fine-tuned weights from %s", weight_file)
    else:
        logger.warning(
            "Weight file not found at '%s' – running with ImageNet pretrained "
            "weights only. Fine-tune the model before production use.",
            weight_file,
        )

    model.to(device)
    model.eval()
    return model


@torch.no_grad()
def predict(
    model: nn.Module,
    image_tensor: torch.Tensor,
    device: torch.device,
) -> Tuple[int, float]:
    """
    Run a single forward pass.

    Args:
        model:        EfficientNet model already on *device* and in eval mode.
        image_tensor: CHW tensor (no batch dimension) produced by INFERENCE_TRANSFORM.
        device:       Target device for inference.

    Returns:
        (class_index, confidence) where confidence ∈ [0, 1].
    """
    tensor = image_tensor.unsqueeze(0).to(device)  # 1 × C × H × W
    logits = model(tensor)
    probs = torch.softmax(logits, dim=1)
    confidence, class_idx = probs.max(dim=1)
    return int(class_idx.item()), float(confidence.item())
