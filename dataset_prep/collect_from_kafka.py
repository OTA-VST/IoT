"""
Scenario 3 – No images yet.

Subscribe to the Kafka 'camera.images' topic and save each frame as a JPEG
file to disk so that annotators can label them later.

Output layout:
  raw_images/
    line1-cam01/
      20260721_140000_001.jpg
      20260721_140000_002.jpg
      ...
    line1-cam02/
      ...

Usage:
  python collect_from_kafka.py
  python collect_from_kafka.py --max_frames 1000 --interval 1.0
"""

import argparse
import base64
import json
import logging
import signal
import time
from datetime import datetime, timezone
from pathlib import Path

from confluent_kafka import Consumer, KafkaError, KafkaException

from config import (
    COLLECT_FRAME_INTERVAL_S,
    COLLECT_MAX_FRAMES,
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_GROUP_ID,
    KAFKA_TOPIC,
    RAW_DIR,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def run(max_frames: int, interval_s: float, output_dir: str) -> None:
    consumer = Consumer(
        {
            "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
            "group.id": KAFKA_GROUP_ID,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": True,
        }
    )
    consumer.subscribe([KAFKA_TOPIC])
    logger.info("Collecting frames from topic '%s' -> %s", KAFKA_TOPIC, output_dir)

    running = True
    saved: dict[str, int] = {}   # device_id → count
    last_saved: dict[str, float] = {}
    total = 0

    def _shutdown(sig, _f):
        nonlocal running
        logger.info("Shutting down…")
        running = False

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        while running:
            if max_frames and total >= max_frames:
                logger.info("Reached max_frames=%d. Stopping.", max_frames)
                break

            msg = consumer.poll(timeout=1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                raise KafkaException(msg.error())

            try:
                payload = json.loads(msg.value().decode("utf-8"))
                device_id: str = payload.get("device_id", "unknown")
                image_b64: str = payload.get("image") or payload.get("image_b64", "")
                if not image_b64:
                    continue

                # Throttle per device
                now = time.monotonic()
                if now - last_saved.get(device_id, 0.0) < interval_s:
                    continue
                last_saved[device_id] = now

                # Determine output path
                device_dir = Path(output_dir) / device_id
                device_dir.mkdir(parents=True, exist_ok=True)

                idx = saved.get(device_id, 0) + 1
                ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                filename = device_dir / f"{ts}_{idx:04d}.jpg"

                filename.write_bytes(base64.b64decode(image_b64))
                saved[device_id] = idx
                total += 1

                if total % 50 == 0:
                    logger.info("Saved %d frames total: %s", total, dict(saved))

            except Exception as exc:
                logger.error("Error saving frame: %s", exc, exc_info=True)

    finally:
        consumer.close()
        logger.info("Done. Total frames saved: %d  breakdown: %s", total, dict(saved))
        logger.info(
            "Next step: annotate images in '%s' then run split_dataset.py", output_dir
        )


def _parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Collect raw frames from Kafka to disk")
    p.add_argument("--max_frames", type=int, default=COLLECT_MAX_FRAMES,
                   help="Stop after N frames (0 = unlimited)")
    p.add_argument("--interval", type=float, default=COLLECT_FRAME_INTERVAL_S,
                   help="Min seconds between saved frames per device")
    p.add_argument("--output_dir", default=RAW_DIR,
                   help="Output root directory")
    return p.parse_args()


if __name__ == "__main__":
    args = _parse()
    run(args.max_frames, args.interval, args.output_dir)
