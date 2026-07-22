"""
RTSP Camera -> Kafka Ingestion Service.

Pipeline (timelapse mode):
  RTSP stream (カメラ)
      -> OpenCV VideoCapture
      -> JPEG encode
      -> base64 encode
      -> JSON envelope
      -> Kafka [camera.images]

Pipeline (kafka trigger mode):
  Kafka [camera.trigger]  (message from modbus_client)
      -> capture single frame from RTSP
      -> JPEG encode -> base64 -> JSON envelope
      -> Kafka [camera.images]

Set TRIGGER_MODE=kafka to enable event-driven capture.

Output message schema (consumed by ai_inference/inference.py):
  {
    "device_id":    "line1-cam01",
    "camera_id":    "cam01",
    "timestamp":    "2026-07-21T05:00:00.123Z",
    "image":        "<base64-encoded JPEG>",
    "trigger_type": "product_pass"   // only present in kafka mode
  }
"""

import base64
import json
import logging
import signal
import time
from datetime import datetime, timezone

import cv2
from confluent_kafka import Consumer, KafkaError, Producer

from config import (
    CAMERA_ID,
    CAPTURE_INTERVAL_MS,
    DEVICE_ID,
    JPEG_QUALITY,
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_CONSUMER_GROUP,
    KAFKA_OUTPUT_TOPIC,
    KAFKA_TRIGGER_TOPIC,
    MAX_RECONNECT_ATTEMPTS,
    RECONNECT_DELAY_S,
    RTSP_URL,
    TRIGGER_MODE,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# RTSP capture helpers
# ---------------------------------------------------------------------------

def _open_capture(url: str) -> cv2.VideoCapture:
    """Open an RTSP stream with minimal buffer to avoid stale frames."""
    cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


def _encode_jpeg(frame) -> bytes:
    """Encode a BGR frame to JPEG bytes."""
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return buf.tobytes()


def _build_payload(jpeg_bytes: bytes, trigger_type: str | None = None) -> bytes:
    """Wrap JPEG bytes in the JSON envelope expected by the AI inference service."""
    payload = {
        "device_id": DEVICE_ID,
        "camera_id": CAMERA_ID,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "image": base64.b64encode(jpeg_bytes).decode("ascii"),
    }
    if trigger_type:
        payload["trigger_type"] = trigger_type
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------------------
# RTSP connection with retry
# ---------------------------------------------------------------------------

def _connect_rtsp(reconnect_count: int) -> tuple[cv2.VideoCapture | None, int]:
    """Attempt to open RTSP; returns (cap, new_reconnect_count)."""
    logger.info("Connecting to RTSP stream...")
    cap = _open_capture(RTSP_URL)
    if not cap.isOpened():
        reconnect_count += 1
        logger.warning(
            "RTSP connection failed (attempt %d/%d). Retrying in %.0fs...",
            reconnect_count, MAX_RECONNECT_ATTEMPTS, RECONNECT_DELAY_S,
        )
        return None, reconnect_count
    logger.info("RTSP stream connected.")
    return cap, 0


# ---------------------------------------------------------------------------
# Mode A: Timelapse (original behaviour)
# ---------------------------------------------------------------------------

def _run_timelapse(producer: Producer) -> None:
    logger.info(
        "Starting timelapse capture  device_id=%s  rtsp=%s  interval=%dms",
        DEVICE_ID, RTSP_URL, CAPTURE_INTERVAL_MS,
    )

    running = True
    reconnect_count = 0
    cap: cv2.VideoCapture | None = None
    published = errors = 0
    interval_s = CAPTURE_INTERVAL_MS / 1000.0

    def _shutdown(sig, _frame) -> None:
        nonlocal running
        logger.info("Signal %s - shutting down...", sig)
        running = False

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        while running:
            if cap is None or not cap.isOpened():
                cap, reconnect_count = _connect_rtsp(reconnect_count)
                if cap is None:
                    if reconnect_count >= MAX_RECONNECT_ATTEMPTS:
                        logger.error("Max reconnect attempts reached. Exiting.")
                        break
                    time.sleep(RECONNECT_DELAY_S)
                    continue

            t0 = time.monotonic()
            ret, frame = cap.read()
            if not ret or frame is None:
                logger.warning("Frame read failed - reconnecting...")
                cap.release()
                cap = None
                continue

            try:
                message = _build_payload(_encode_jpeg(frame))
                producer.produce(KAFKA_OUTPUT_TOPIC, key=DEVICE_ID.encode(), value=message)
                producer.poll(0)
                published += 1
                if published % 100 == 0:
                    logger.info(
                        "Stats - published: %d, errors: %d, frame: %dx%d",
                        published, errors, frame.shape[1], frame.shape[0],
                    )
            except Exception as exc:
                errors += 1
                logger.error("Publish error: %s", exc, exc_info=True)

            elapsed = time.monotonic() - t0
            sleep_for = interval_s - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)
    finally:
        if cap and cap.isOpened():
            cap.release()
        logger.info("Timelapse shutdown - published=%d, errors=%d", published, errors)


# ---------------------------------------------------------------------------
# Mode B: Kafka trigger (event-driven capture)
# ---------------------------------------------------------------------------

def _run_kafka_trigger(producer: Producer) -> None:
    logger.info(
        "Starting Kafka-triggered capture  device_id=%s  trigger_topic=%s",
        DEVICE_ID, KAFKA_TRIGGER_TOPIC,
    )

    consumer = Consumer({
        "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
        "group.id": KAFKA_CONSUMER_GROUP,
        "auto.offset.reset": "latest",
        "enable.auto.commit": True,
    })
    consumer.subscribe([KAFKA_TRIGGER_TOPIC])

    running = True
    reconnect_count = 0
    cap: cv2.VideoCapture | None = None
    published = errors = 0

    def _shutdown(sig, _frame) -> None:
        nonlocal running
        logger.info("Signal %s - shutting down...", sig)
        running = False

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        while running:
            # Keep RTSP stream open
            if cap is None or not cap.isOpened():
                cap, reconnect_count = _connect_rtsp(reconnect_count)
                if cap is None:
                    if reconnect_count >= MAX_RECONNECT_ATTEMPTS:
                        logger.error("Max reconnect attempts reached. Exiting.")
                        break
                    time.sleep(RECONNECT_DELAY_S)
                    continue

            # Poll for trigger message (100 ms timeout to keep RTSP alive)
            msg = consumer.poll(timeout=0.1)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                logger.error("Kafka consumer error: %s", msg.error())
                continue

            # Parse trigger metadata
            trigger_type = "product_pass"
            try:
                trigger_data = json.loads(msg.value().decode("utf-8"))
                trigger_type = trigger_data.get("event", "product_pass")
                logger.debug("Trigger received: %s", trigger_data)
            except Exception:
                pass

            # Capture frame on trigger
            # Flush buffer to grab the freshest frame
            for _ in range(3):
                ret, frame = cap.read()
            if not ret or frame is None:
                logger.warning("Frame read failed on trigger - reconnecting...")
                cap.release()
                cap = None
                continue

            try:
                message = _build_payload(_encode_jpeg(frame), trigger_type=trigger_type)
                producer.produce(KAFKA_OUTPUT_TOPIC, key=DEVICE_ID.encode(), value=message)
                producer.poll(0)
                published += 1
                logger.info(
                    "Trigger capture sent  trigger=%s  total=%d",
                    trigger_type, published,
                )
            except Exception as exc:
                errors += 1
                logger.error("Publish error: %s", exc, exc_info=True)

    finally:
        consumer.close()
        if cap and cap.isOpened():
            cap.release()
        logger.info("Trigger-mode shutdown - published=%d, errors=%d", published, errors)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run() -> None:
    producer = Producer({
        "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
        "linger.ms": 5,
        "compression.type": "lz4",
    })

    try:
        if TRIGGER_MODE == "kafka":
            _run_kafka_trigger(producer)
        else:
            if TRIGGER_MODE != "timelapse":
                logger.warning("Unknown TRIGGER_MODE=%r; falling back to timelapse", TRIGGER_MODE)
            _run_timelapse(producer)
    finally:
        producer.flush()


if __name__ == "__main__":
    run()
