"""
Export EfficientNet-B0 PyTorch model to ONNX format for edge deployment.

Usage:
    python export_onnx.py [--weights PATH] [--output PATH] [--quantize] [--simplify]

Options:
    --weights    Path to .pth weights file  (default: ../ai_inference/weights/efficientnet_b0_inspection.pth)
    --output     Output .onnx file path     (default: ./weights/model.onnx)
    --num-classes  Number of output classes (default: 4)
    --quantize   Apply dynamic INT8 quantization (reduces model size ~4x, CPU only)
    --simplify   Run onnx-simplifier to fold constants and remove dead nodes
    --opset      ONNX opset version         (default: 17)

Requirements:
    pip install torch torchvision onnx onnx-simplifier

TensorRT conversion (on Jetson / x86 with NVIDIA GPU):
    trtexec --onnx=model.onnx --saveEngine=model.trt --fp16
"""

import argparse
import logging
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

DEFAULT_WEIGHTS = Path(__file__).parent.parent / "ai_inference" / "weights" / "efficientnet_b0_inspection.pth"
DEFAULT_OUTPUT  = Path(__file__).parent / "weights" / "model.onnx"


def export(
    weights_path: Path,
    output_path: Path,
    num_classes: int,
    opset: int,
    quantize: bool,
    simplify: bool,
) -> None:
    import torch

    # Import model builder from ai_inference
    sys.path.insert(0, str(Path(__file__).parent.parent / "ai_inference"))
    from model import build_model, INFERENCE_TRANSFORM  # noqa: F401

    output_path.parent.mkdir(parents=True, exist_ok=True)

    log.info("Loading model (num_classes=%d)...", num_classes)
    model = build_model(num_classes, pretrained=False)

    if weights_path.is_file():
        state = torch.load(weights_path, map_location="cpu", weights_only=True)
        model.load_state_dict(state)
        log.info("Loaded weights from %s", weights_path)
    else:
        log.warning("Weight file not found at %s — using random weights", weights_path)

    model.eval()

    # Dummy input matching INFERENCE_TRANSFORM output (1 × 3 × 224 × 224)
    dummy = torch.zeros(1, 3, 224, 224)

    log.info("Exporting to ONNX (opset=%d)...", opset)
    torch.onnx.export(
        model,
        dummy,
        str(output_path),
        opset_version=opset,
        input_names=["image"],
        output_names=["logits"],
        dynamic_axes={"image": {0: "batch_size"}, "logits": {0: "batch_size"}},
        export_params=True,
    )
    log.info("ONNX model saved to %s  (%.1f MB)", output_path, output_path.stat().st_size / 1e6)

    if simplify:
        try:
            import onnx
            from onnxsim import simplify as onnxsim

            log.info("Running onnx-simplifier...")
            model_onnx = onnx.load(str(output_path))
            simplified, check = onnxsim(model_onnx)
            if check:
                onnx.save(simplified, str(output_path))
                log.info("Simplified ONNX saved  (%.1f MB)", output_path.stat().st_size / 1e6)
            else:
                log.warning("onnx-simplifier check failed — using original")
        except ImportError:
            log.warning("onnx-simplifier not installed: pip install onnx-simplifier")

    if quantize:
        try:
            from onnxruntime.quantization import quantize_dynamic, QuantType

            q_path = output_path.with_name(output_path.stem + "_int8.onnx")
            log.info("Applying INT8 dynamic quantization...")
            quantize_dynamic(str(output_path), str(q_path), weight_type=QuantType.QInt8)
            log.info("Quantized model saved to %s  (%.1f MB)", q_path, q_path.stat().st_size / 1e6)
        except ImportError:
            log.warning("onnxruntime not installed: pip install onnxruntime")

    log.info("Export complete.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export PyTorch model to ONNX")
    parser.add_argument("--weights",     type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--output",      type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--num-classes", type=int,  default=4)
    parser.add_argument("--opset",       type=int,  default=17)
    parser.add_argument("--quantize",    action="store_true")
    parser.add_argument("--simplify",    action="store_true")
    args = parser.parse_args()

    export(
        weights_path=args.weights,
        output_path=args.output,
        num_classes=args.num_classes,
        opset=args.opset,
        quantize=args.quantize,
        simplify=args.simplify,
    )


if __name__ == "__main__":
    main()
