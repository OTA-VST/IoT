"""
RTSP Camera -> Kafka Ingestion Service.

Pipeline:
  RTSP stream (カメラ)
      -> OpenCV VideoCapture
      -> JPEG encode
      -> base64 encode
      -> JSON envelope
      -> Kafka [camera.images]

Output message schema (consumed by ai_inference/inference.py):
  {
    "device_id":  "line1-cam01",
    "camera_id":  "cam01",
    "timestamp":  "2026-07-21T05:00:00.123Z",
    "image":      "<base64-encoded JPEG>"
  }
"""

import base64
import json
import logging
import signal
import time
from datetime import datetime, timezone

import cv2
from confluent_kafka import Producer

from config import (
    CAMERA_ID,
    CAPTURE_INTERVAL_MS,
    DEVICE_ID,
    JPEG_QUALITY,
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_OUTPUT_TOPIC,
    MAX_RECONNECT_ATTEMPTS,
    RECONNECT_DELAY_S,
    RTSP_URL,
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


def _build_payload(jpeg_bytes: bytes) -> bytes:
    """Wrap JPEG bytes in the JSON envelope expected by the AI inference service."""
    payload = {
        "device_id": DEVICE_ID,
        "camera_id": CAMERA_ID,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "image": base64.b64encode(jpeg_bytes).decode("ascii"),
    }
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def run() -> None:
    logger.info(
        "Starting camera service  device_id=%s  rtsp=%s  interval=%dms",
        DEVICE_ID, RTSP_URL, CAPTURE_INTERVAL_MS,
    )

    producer = Producer(
        {
            "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
            "linger.ms": 5,
            "compression.type": "lz4",
        }
    )

    running = True
    reconnect_count = 0
    cap: cv2.VideoCapture | None = None

    def _shutdown(sig, _frame) -> None:
        nonlocal running
        logger.info("Received signal %s - shutting down...", sig)
        running = False

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    published = errors = 0
    interval_s = CAPTURE_INTERVAL_MS / 1000.0

    try:
        while running:
            # ---- (re)connect ------------------------------------------------
            if cap is None or not cap.isOpened():
                logger.info("Connecting to RTSP stream...")
                cap = _open_capture(RTSP_URL)

                if not cap.isOpened():
                    reconnect_count += 1
                    logger.warning(
                        "Connection failed (attempt %d/%d). Retrying in %.0fs...",
                        reconnect_count, MAX_RECONNECT_ATTEMPTS, RECONNECT_DELAY_S,
                    )
                    if reconnect_count >= MAX_RECONNECT_ATTEMPTS:
                        logger.error("Max reconnect attempts reached. Exiting.")
                        break
                    time.sleep(RECONNECT_DELAY_S)
                    cap = None
                    continue

                reconnect_count = 0
                logger.info("RTSP stream connected.")

            # ---- capture frame ----------------------------------------------
            t0 = time.monotonic()
            ret, frame = cap.read()

            if not ret or frame is None:
                logger.warning("Frame read failed - reconnecting...")
                cap.release()
                cap = None
                continue

            # ---- encode & publish -------------------------------------------
            try:
                jpeg_bytes = _encode_jpeg(frame)
                message = _build_payload(jpeg_bytes)

                producer.produce(
                    KAFKA_OUTPUT_TOPIC,
                    key=DEVICE_ID.encode(),
                    value=message,
                )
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

            # ---- throttle ---------------------------------------------------
            elapsed = time.monotonic() - t0
            sleep_for = interval_s - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)

    finally:
        if cap and cap.isOpened():
            cap.release()
        producer.flush()
        logger.info("Shutdown complete - published=%d, errors=%d", published, errors)


if __name__ == "__main__":
    run()
