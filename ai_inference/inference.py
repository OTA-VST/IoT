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

import requests
import torch
from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from PIL import Image

from config import (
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
    MODEL_NUM_CLASSES,
    MODEL_PATH,
)
from model import INFERENCE_TRANSFORM, load_model, predict

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers (public for unit tests)
# ---------------------------------------------------------------------------

def _parse_message(raw: bytes) -> dict[str, Any] | None:
    """
    Parse raw Kafka bytes into a normalised message dict.

    Returns None on any parse / validation error so the caller can skip bad messages.

    Returned keys: device_id, camera_id, timestamp, frame_bytes
    """
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        logger.warning("Failed to decode JSON message")
        return None

    frame_b64: str | None = (
        payload.get("image")
        or payload.get("image_b64")
        or payload.get("frame")
    )
    if not frame_b64:
        logger.warning("Message missing image field: %s", list(payload.keys()))
        return None

    try:
        frame_bytes = base64.b64decode(frame_b64)
    except Exception:
        logger.warning("Failed to base64-decode image field")
        return None

    return {
        "device_id": payload.get("device_id", "unknown"),
        "camera_id": payload.get("camera_id", payload.get("device_id", "unknown")),
        "timestamp": payload.get("timestamp"),
        "frame_bytes": frame_bytes,
    }


def _build_result(
    device_id: str,
    camera_id: str,
    timestamp_captured: str | None,
    class_idx: int,
    confidence: float,
    class_names: list[str],
    confidence_threshold: float,
) -> dict[str, Any]:
    """Build the output message dict from inference results."""
    label = class_names[class_idx] if class_idx < len(class_names) else str(class_idx)
    return {
        "device_id": device_id,
        "camera_id": camera_id,
        "timestamp_captured": timestamp_captured,
        "timestamp_inferred": datetime.now(timezone.utc).isoformat(),
        "result": "OK" if label == "OK" else "NG",
        "defect_class": label,
        "confidence": round(confidence, 4),
        "needs_review": confidence < confidence_threshold,
    }


def _post_result(result: dict[str, Any]) -> None:
    """
    POST a single inspection result to the API server for immediate persistence.

    Non-blocking intent: uses a short timeout and swallows exceptions so that
    API unavailability never stalls the inference loop.
    """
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
        logger.warning("Failed to POST inspection result to API server: %s", exc)


def _send_to_dlq(producer: Producer, raw_value: bytes, offset: int, error: Exception) -> None:
    """
    Forward a failed message to the Dead Letter Queue topic.

    DLQ message schema:
      {
        "original_topic":  "camera.images",
        "original_offset": 12345,
        "error":           "...",
        "timestamp":       "2026-07-21T05:00:00Z",
        "original_value":  "<first 1000 chars of original message>"
      }
    """
    try:
        dlq_payload = json.dumps({
            "original_topic":  KAFKA_INPUT_TOPIC,
            "original_offset": offset,
            "error":           str(error),
            "timestamp":       datetime.now(timezone.utc).isoformat(),
            "original_value":  raw_value.decode("utf-8", errors="replace")[:1000],
        }, ensure_ascii=False).encode("utf-8")
        producer.produce(KAFKA_DLQ_TOPIC, value=dlq_payload)
        producer.poll(0)
        logger.info("Sent failed message (offset=%d) to DLQ topic '%s'", offset, KAFKA_DLQ_TOPIC)
    except Exception as dlq_exc:
        logger.error("Failed to send message to DLQ: %s", dlq_exc)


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
                parsed = _parse_message(msg.value())
                if parsed is None:
                    errors += 1
                    _send_to_dlq(producer, msg.value(), msg.offset(),
                                 ValueError("Failed to parse message"))
                    continue

                image = Image.open(io.BytesIO(parsed["frame_bytes"])).convert("RGB")
                tensor = INFERENCE_TRANSFORM(image)
                class_idx, confidence = predict(model, tensor, device)
                result = _build_result(
                    device_id=parsed["device_id"],
                    camera_id=parsed["camera_id"],
                    timestamp_captured=parsed["timestamp"],
                    class_idx=class_idx,
                    confidence=confidence,
                    class_names=CLASS_NAMES,
                    confidence_threshold=CONFIDENCE_THRESHOLD,
                )

                # Publish to Kafka (consumed by spark_aggregator)
                producer.produce(
                    KAFKA_OUTPUT_TOPIC,
                    key=(parsed["device_id"] or "unknown").encode(),
                    value=json.dumps(result, ensure_ascii=False).encode("utf-8"),
                )
                producer.poll(0)

                # Direct write to API server for real-time persistence
                _post_result(result)

                processed += 1
                if processed % 50 == 0:
                    logger.info(
                        "Stats - processed: %d, errors: %d", processed, errors
                    )

            except Exception as exc:
                errors += 1
                logger.error(
                    "Error processing message offset=%s: %s",
                    msg.offset(),
                    exc,
                    exc_info=True,
                )
                _send_to_dlq(producer, msg.value(), msg.offset(), exc)

    finally:
        consumer.close()
        producer.flush()
        logger.info("Shutdown complete - processed=%d, errors=%d", processed, errors)


if __name__ == "__main__":
    run()
