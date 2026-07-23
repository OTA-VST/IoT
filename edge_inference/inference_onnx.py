"""
Edge AI Inference — ONNX Runtime Kafka Consumer.

PyTorch は不要。onnxruntime のみで動作するため、
Jetson Nano / Raspberry Pi / 軽量 x86 サーバーへのデプロイが容易。

Pipeline:
  Kafka (camera.images)
      → base64-decode image
      → ONNX Runtime inference
      → POST to api-server  (+ Kafka ai.inspection.results)

Input message schema (JSON):
  { "device_id": "line1-cam01", "camera_id": "cam01",
    "timestamp": "2026-07-22T...", "image": "<base64 JPEG>" }

Output message schema (JSON):
  { "device_id": "...", "camera_id": "...",
    "timestamp_captured": "...", "timestamp_inferred": "...",
    "result": "OK"|"NG", "defect_class": "...",
    "confidence": 0.95, "needs_review": false }
"""

import base64
import io
import json
import logging
import os
import signal
import time
from datetime import datetime, timezone
from typing import Any

import numpy as np
import requests
from confluent_kafka import Consumer, KafkaError, Producer
from PIL import Image

from config_edge import (
    API_KEY,
    API_POST_TIMEOUT_S,
    API_SERVER_URL,
    CLASS_NAMES,
    CONFIDENCE_THRESHOLD,
    IMAGE_SIZE,
    KAFKA_AUTO_OFFSET_RESET,
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_DLQ_TOPIC,
    KAFKA_GROUP_ID,
    KAFKA_INPUT_TOPIC,
    KAFKA_OUTPUT_TOPIC,
    MODEL_PATH,
    PROVIDERS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

# ImageNet normalisation (same as training)
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD  = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def _preprocess(img: Image.Image) -> np.ndarray:
    """Resize, normalize, and add batch dimension.  Returns float32 NCHW."""
    img = img.resize((IMAGE_SIZE, IMAGE_SIZE), Image.BILINEAR).convert("RGB")
    arr = np.array(img, dtype=np.float32) / 255.0          # HWC [0,1]
    arr = (arr - _MEAN) / _STD                              # normalize
    arr = arr.transpose(2, 0, 1)                            # HWC → CHW
    return arr[np.newaxis, ...]                             # → NCHW


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max())
    return e / e.sum()


def _load_session():
    import onnxruntime as ort

    logger.info("Loading ONNX model from '%s'  providers=%s", MODEL_PATH, PROVIDERS)
    sess = ort.InferenceSession(MODEL_PATH, providers=PROVIDERS)
    input_name = sess.get_inputs()[0].name
    logger.info("ONNX session ready  input='%s'", input_name)

    # Warmup: run dummy inference to trigger JIT compilation so the first
    # real frame is processed at full speed instead of taking 5-10× longer.
    _warmup(sess, input_name)

    return sess, input_name


def _warmup(sess, input_name: str, n: int = 5) -> None:
    """Run n dummy forward passes to pre-compile ONNX kernels."""
    dummy = np.zeros((1, 3, IMAGE_SIZE, IMAGE_SIZE), dtype=np.float32)
    import time
    t0 = time.monotonic()
    for i in range(n):
        sess.run(None, {input_name: dummy})
    elapsed_ms = (time.monotonic() - t0) * 1000
    logger.info(
        "Warmup complete: %d passes in %.0f ms (avg %.0f ms/pass)",
        n, elapsed_ms, elapsed_ms / n,
    )


def _infer(sess, input_name: str, tensor: np.ndarray) -> tuple[int, float]:
    logits = sess.run(None, {input_name: tensor})[0][0]     # shape: (num_classes,)
    probs  = _softmax(logits)
    cls    = int(np.argmax(probs))
    conf   = float(probs[cls])
    return cls, conf


def _parse_message(raw: bytes) -> dict[str, Any] | None:
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return None
    frame_b64 = payload.get("image") or payload.get("image_b64") or payload.get("frame")
    if not frame_b64:
        return None
    try:
        frame_bytes = base64.b64decode(frame_b64)
    except Exception:
        return None
    return {
        "device_id": payload.get("device_id", "unknown"),
        "camera_id": payload.get("camera_id", payload.get("device_id", "unknown")),
        "timestamp": payload.get("timestamp"),
        "frame_bytes": frame_bytes,
    }


def _build_result(
    device_id: str, camera_id: str, ts_captured: str | None,
    cls: int, conf: float,
) -> dict[str, Any]:
    label = CLASS_NAMES[cls] if cls < len(CLASS_NAMES) else str(cls)
    return {
        "device_id":          device_id,
        "camera_id":          camera_id,
        "timestamp_captured": ts_captured,
        "timestamp_inferred": datetime.now(timezone.utc).isoformat(),
        "result":             "OK" if label == "OK" else "NG",
        "defect_class":       label,
        "confidence":         round(conf, 4),
        "needs_review":       conf < CONFIDENCE_THRESHOLD,
    }


def _post_result(result: dict[str, Any]) -> None:
    if not API_SERVER_URL:
        return
    try:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if API_KEY:
            headers["X-Api-Key"] = API_KEY
        resp = requests.post(
            f"{API_SERVER_URL}/api/inspections",
            json=result,
            headers=headers,
            timeout=API_POST_TIMEOUT_S,
        )
        resp.raise_for_status()
    except Exception as exc:
        logger.warning("Failed to POST result: %s", exc)


def run() -> None:
    sess, input_name = _load_session()

    consumer = Consumer({
        "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
        "group.id": KAFKA_GROUP_ID,
        "auto.offset.reset": KAFKA_AUTO_OFFSET_RESET,
        "enable.auto.commit": True,
        "session.timeout.ms": 30_000,
    })
    producer = Producer({
        "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
        "linger.ms": 5,
        "compression.type": "lz4",
    })
    consumer.subscribe([KAFKA_INPUT_TOPIC])
    logger.info("Edge inference listening on topic='%s'", KAFKA_INPUT_TOPIC)

    running = True

    def _shutdown(sig, _frame) -> None:
        nonlocal running
        logger.info("Signal %s — shutting down...", sig)
        running = False

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    processed = errors = 0
    t_start = time.monotonic()

    try:
        while running:
            msg = consumer.poll(timeout=1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                logger.error("Kafka error: %s", msg.error())
                continue

            try:
                parsed = _parse_message(msg.value())
                if parsed is None:
                    errors += 1
                    continue

                image  = Image.open(io.BytesIO(parsed["frame_bytes"])).convert("RGB")
                tensor = _preprocess(image)
                cls, conf = _infer(sess, input_name, tensor)
                result = _build_result(
                    parsed["device_id"], parsed["camera_id"],
                    parsed["timestamp"], cls, conf,
                )

                producer.produce(
                    KAFKA_OUTPUT_TOPIC,
                    key=(parsed["device_id"] or "unknown").encode(),
                    value=json.dumps(result, ensure_ascii=False).encode("utf-8"),
                )
                producer.poll(0)
                _post_result(result)

                processed += 1
                if processed % 50 == 0:
                    elapsed = time.monotonic() - t_start
                    fps = processed / elapsed if elapsed > 0 else 0
                    logger.info(
                        "Stats — processed=%d  errors=%d  avg=%.1f fps",
                        processed, errors, fps,
                    )

            except Exception as exc:
                errors += 1
                logger.error("Processing error offset=%s: %s", msg.offset(), exc, exc_info=True)

                # Send to DLQ
                try:
                    dlq = json.dumps({
                        "original_topic": KAFKA_INPUT_TOPIC,
                        "original_offset": msg.offset(),
                        "error": str(exc),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }).encode("utf-8")
                    producer.produce(KAFKA_DLQ_TOPIC, value=dlq)
                    producer.poll(0)
                except Exception:
                    pass

    finally:
        consumer.close()
        producer.flush()
        logger.info("Edge inference shutdown — processed=%d  errors=%d", processed, errors)


if __name__ == "__main__":
    run()
