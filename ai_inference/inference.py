"""
AI Inspection Kafka Consumer.

Pipeline:
  Kafka (camera.images)
      → base64-decode image
      → EfficientNet-B0 inference
      → Kafka (ai.inspection.results)

Input message schema (JSON):
  {
    "device_id":   "line1-cam01",   // required
    "camera_id":   "cam01",         // optional alias
    "timestamp":   "2026-07-21T05:00:00Z",
    "image":       "<base64-encoded JPEG/PNG bytes>"
  }

Output message schema (JSON):
  {
    "device_id":          "line1-cam01",
    "camera_id":          "cam01",
    "timestamp_captured": "2026-07-21T05:00:00Z",
    "timestamp_inferred": "2026-07-21T05:00:00.123Z",
    "result":             "OK" | "NG",
    "defect_class":       "OK" | "scratch" | "dent" | "stain",
    "confidence":         0.9731,
    "needs_review":       false
  }
"""

import base64
import io
import json
import logging
import signal
from datetime import datetime, timezone
from typing import Any

import torch
from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from PIL import Image

from config import (
    CLASS_NAMES,
    CONFIDENCE_THRESHOLD,
    IMAGE_SIZE,
    KAFKA_AUTO_OFFSET_RESET,
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_GROUP_ID,
    KAFKA_INPUT_TOPIC,
    KAFKA_OUTPUT_TOPIC,
    MODEL_NUM_CLASSES,
    MODEL_PATH,
)
from model import INFERENCE_TRANSFORM, load_model, predict

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _decode_image(payload: dict[str, Any]) -> Image.Image:
    """Extract and decode the base64 image from the Kafka message payload."""
    raw: str | None = payload.get("image") or payload.get("image_b64")
    if not raw:
        raise ValueError("Payload missing 'image' field")
    image_bytes = base64.b64decode(raw)
    return Image.open(io.BytesIO(image_bytes)).convert("RGB")


def _build_result(
    payload: dict[str, Any],
    class_idx: int,
    confidence: float,
) -> dict[str, Any]:
    label = CLASS_NAMES[class_idx] if class_idx < len(CLASS_NAMES) else str(class_idx)
    return {
        "device_id": payload.get("device_id", "unknown"),
        "camera_id": payload.get("camera_id", payload.get("device_id", "unknown")),
        "timestamp_captured": payload.get("timestamp"),
        "timestamp_inferred": datetime.now(timezone.utc).isoformat(),
        "result": "OK" if label == "OK" else "NG",
        "defect_class": label,
        "confidence": round(confidence, 4),
        "needs_review": confidence < CONFIDENCE_THRESHOLD,
    }


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def run() -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    logger.info("Inference device: %s", device)

    model = load_model(MODEL_PATH, MODEL_NUM_CLASSES, device)

    consumer = Consumer(
        {
            "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
            "group.id": KAFKA_GROUP_ID,
            "auto.offset.reset": KAFKA_AUTO_OFFSET_RESET,
            "enable.auto.commit": True,
            "session.timeout.ms": 30_000,
        }
    )
    producer = Producer(
        {
            "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
            "linger.ms": 5,
            "compression.type": "lz4",
        }
    )

    consumer.subscribe([KAFKA_INPUT_TOPIC])
    logger.info(
        "Listening on topic='%s', publishing to='%s'",
        KAFKA_INPUT_TOPIC,
        KAFKA_OUTPUT_TOPIC,
    )

    running = True

    def _handle_shutdown(sig, _frame) -> None:
        nonlocal running
        logger.info("Received signal %s – shutting down…", sig)
        running = False

    signal.signal(signal.SIGINT, _handle_shutdown)
    signal.signal(signal.SIGTERM, _handle_shutdown)

    processed = errors = 0

    try:
        while running:
            msg = consumer.poll(timeout=1.0)

            if msg is None:
                continue

            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                raise KafkaException(msg.error())

            try:
                payload: dict = json.loads(msg.value().decode("utf-8"))
                image = _decode_image(payload)
                tensor = INFERENCE_TRANSFORM(image)
                class_idx, confidence = predict(model, tensor, device)
                result = _build_result(payload, class_idx, confidence)

                producer.produce(
                    KAFKA_OUTPUT_TOPIC,
                    key=(payload.get("device_id") or "unknown").encode(),
                    value=json.dumps(result, ensure_ascii=False).encode("utf-8"),
                )
                producer.poll(0)

                processed += 1
                if processed % 50 == 0:
                    logger.info(
                        "Stats – processed: %d, errors: %d", processed, errors
                    )

            except Exception as exc:
                errors += 1
                logger.error(
                    "Error processing message offset=%s: %s",
                    msg.offset(),
                    exc,
                    exc_info=True,
                )

    finally:
        consumer.close()
        producer.flush()
        logger.info("Shutdown complete – processed=%d, errors=%d", processed, errors)


if __name__ == "__main__":
    run()
