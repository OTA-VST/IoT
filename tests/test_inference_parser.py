"""
Unit tests for ai_inference/inference.py - JSON parsing and envelope building.
Does NOT require Kafka or GPU. The Kafka consumer loop is mocked.
"""
import base64
import importlib
import io
import json
import sys
import types
import unittest.mock as mock
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Path setup: ai_inference MUST come before api_server in sys.path so that
# "config" resolves to ai_inference/config.py, not api_server/config.py.
# ---------------------------------------------------------------------------
_REPO = Path(__file__).parent.parent
_AI_DIR = str(_REPO / "ai_inference")
if _AI_DIR not in sys.path:
    sys.path.insert(0, _AI_DIR)  # insert at front

# ---------------------------------------------------------------------------
# Stub confluent_kafka (not installed in test env)
# ---------------------------------------------------------------------------
_confluent_kafka = types.ModuleType("confluent_kafka")
_confluent_kafka.Consumer = mock.MagicMock()
_confluent_kafka.Producer = mock.MagicMock()
_confluent_kafka.KafkaError = type("KafkaError", (Exception,), {"_PARTITION_EOF": -191})
_confluent_kafka.KafkaException = type("KafkaException", (Exception,), {})
sys.modules["confluent_kafka"] = _confluent_kafka


@pytest.fixture(scope="module")
def inference_mod():
    # Load ai_inference/config.py explicitly (avoids api_server/config.py collision)
    import importlib.util
    _spec = importlib.util.spec_from_file_location(
        "config", str(_REPO / "ai_inference" / "config.py")
    )
    _ai_cfg = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_ai_cfg)
    sys.modules["config"] = _ai_cfg

    sys.modules.pop("inference", None)
    sys.modules.pop("model", None)

    # Stub model module to avoid torch GPU loading
    model_stub = types.ModuleType("model")
    model_stub.load_model = mock.MagicMock(return_value=mock.MagicMock())
    model_stub.INFERENCE_TRANSFORM = mock.MagicMock(return_value=mock.MagicMock())
    model_stub.predict = mock.MagicMock(return_value=(0, 0.95))
    sys.modules["model"] = model_stub

    import inference as _inf
    return importlib.reload(_inf)


@pytest.fixture()
def sample_b64_image():
    """Tiny valid JPEG in base64."""
    try:
        from PIL import Image as _PIL
        img = _PIL.new("RGB", (4, 4), color=(255, 128, 0))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        return base64.b64encode(buf.getvalue()).decode()
    except ImportError:
        # Minimal valid-ish bytes
        return base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x00" * 20).decode()


class TestParseMessage:
    def test_valid_message_parsed(self, inference_mod, sample_b64_image):
        payload = {
            "device_id": "line1-cam01",
            "camera_id": "cam01",
            "timestamp": "2026-07-21T05:00:00Z",
            "image": sample_b64_image,
        }
        result = inference_mod._parse_message(json.dumps(payload).encode())
        assert result is not None
        assert result["device_id"] == "line1-cam01"
        assert result["camera_id"] == "cam01"
        assert result["frame_bytes"] is not None

    def test_invalid_json_returns_none(self, inference_mod):
        result = inference_mod._parse_message(b"not-json{{{")
        assert result is None

    def test_missing_frame_returns_none(self, inference_mod):
        payload = {"device_id": "line1-cam01", "camera_id": "cam01",
                   "timestamp": "2026-07-21T05:00:00Z"}
        result = inference_mod._parse_message(json.dumps(payload).encode())
        assert result is None

    def test_invalid_base64_returns_none(self, inference_mod):
        payload = {"device_id": "line1-cam01", "camera_id": "cam01",
                   "timestamp": "2026-07-21T05:00:00Z", "image": "!!!invalid!!!"}
        result = inference_mod._parse_message(json.dumps(payload).encode())
        assert result is None

    def test_frame_key_alias(self, inference_mod, sample_b64_image):
        """Accepts 'frame' as alias for 'image'."""
        payload = {"device_id": "x", "camera_id": "x",
                   "timestamp": "2026-07-21T05:00:00Z", "frame": sample_b64_image}
        result = inference_mod._parse_message(json.dumps(payload).encode())
        assert result is not None


class TestBuildResult:
    def test_ok_result_structure(self, inference_mod):
        res = inference_mod._build_result(
            device_id="line1-cam01",
            camera_id="cam01",
            timestamp_captured="2026-07-21T05:00:00Z",
            class_idx=0,
            confidence=0.95,
            class_names=["OK", "scratch", "dent", "stain"],
            confidence_threshold=0.70,
        )
        assert res["result"] == "OK"
        assert res["defect_class"] == "OK"
        assert res["needs_review"] is False
        assert res["confidence"] == pytest.approx(0.95)

    def test_ng_result_structure(self, inference_mod):
        res = inference_mod._build_result(
            device_id="line1-cam01",
            camera_id="cam01",
            timestamp_captured="2026-07-21T05:00:00Z",
            class_idx=1,
            confidence=0.88,
            class_names=["OK", "scratch", "dent", "stain"],
            confidence_threshold=0.70,
        )
        assert res["result"] == "NG"
        assert res["defect_class"] == "scratch"
        assert res["needs_review"] is False

    def test_low_confidence_sets_needs_review(self, inference_mod):
        res = inference_mod._build_result(
            device_id="line1-cam01",
            camera_id="cam01",
            timestamp_captured="2026-07-21T05:00:00Z",
            class_idx=2,
            confidence=0.55,
            class_names=["OK", "scratch", "dent", "stain"],
            confidence_threshold=0.70,
        )
        assert res["needs_review"] is True

    def test_required_keys_present(self, inference_mod):
        res = inference_mod._build_result(
            device_id="line1-cam01", camera_id="cam01",
            timestamp_captured="2026-07-21T05:00:00Z",
            class_idx=0, confidence=0.9,
            class_names=["OK", "scratch", "dent", "stain"],
            confidence_threshold=0.70,
        )
        for key in ("device_id", "camera_id", "timestamp_captured",
                    "timestamp_inferred", "result", "defect_class",
                    "confidence", "needs_review"):
            assert key in res, f"Missing key: {key}"
