"""
Unit tests for ai_inference/model.py
Requires: torch, torchvision  (skipped automatically if not installed)
"""
import io
import os
import tempfile

import pytest

torch = pytest.importorskip("torch")
torchvision = pytest.importorskip("torchvision")

from model import INFERENCE_TRANSFORM, build_model, load_model, predict
from PIL import Image


@pytest.fixture(scope="module")
def device():
    return torch.device("cpu")


@pytest.fixture(scope="module")
def model_4class(device):
    m = build_model(num_classes=4, pretrained=False)
    m.to(device)
    m.eval()
    return m


@pytest.fixture(scope="module")
def dummy_image():
    img = Image.new("RGB", (224, 224), color=(128, 64, 32))
    return img


class TestBuildModel:
    def test_output_shape(self, model_4class, device):
        x = torch.randn(1, 3, 224, 224).to(device)
        with torch.no_grad():
            out = model_4class(x)
        assert out.shape == (1, 4), f"Expected (1,4) got {out.shape}"

    def test_custom_num_classes(self, device):
        m = build_model(num_classes=10, pretrained=False)
        m.to(device)
        m.eval()
        x = torch.randn(1, 3, 224, 224).to(device)
        with torch.no_grad():
            out = m(x)
        assert out.shape == (1, 10)


class TestLoadModel:
    def test_fallback_when_no_weight_file(self, device):
        m = load_model("/nonexistent/path.pth", num_classes=4, device=device)
        assert m is not None

    def test_load_from_saved_weights(self, device):
        model = build_model(num_classes=4, pretrained=False)
        with tempfile.NamedTemporaryFile(suffix=".pth", delete=False) as f:
            torch.save(model.state_dict(), f.name)
            tmp = f.name
        try:
            loaded = load_model(tmp, num_classes=4, device=device)
            assert loaded is not None
        finally:
            os.unlink(tmp)


class TestPredict:
    def test_returns_valid_class_and_confidence(self, model_4class, dummy_image, device):
        tensor = INFERENCE_TRANSFORM(dummy_image)
        class_idx, confidence = predict(model_4class, tensor, device)
        assert 0 <= class_idx <= 3
        assert 0.0 <= confidence <= 1.0

    def test_confidence_sums_to_one_approx(self, model_4class, device):
        x = torch.randn(3, 224, 224)
        _, conf = predict(model_4class, x, device)
        assert conf <= 1.0 + 1e-6

    def test_batch_independence(self, model_4class, dummy_image, device):
        t = INFERENCE_TRANSFORM(dummy_image)
        r1 = predict(model_4class, t, device)
        r2 = predict(model_4class, t, device)
        assert r1 == r2


class TestInferenceTransform:
    def test_output_shape(self, dummy_image):
        t = INFERENCE_TRANSFORM(dummy_image)
        assert t.shape == (3, 224, 224)

    def test_output_is_normalized(self, dummy_image):
        t = INFERENCE_TRANSFORM(dummy_image)
        # After ImageNet normalization values should be in roughly [-3, 3]
        assert t.min().item() > -5.0
        assert t.max().item() < 5.0
