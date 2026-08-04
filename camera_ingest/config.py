"""
Configuration for the camera ingestion service.
All values can be overridden via environment variables.
"""

import os

# ---------------------------------------------------------------------------
# Camera / RTSP
# ---------------------------------------------------------------------------
RTSP_URL: str = os.getenv("RTSP_URL", "rtsp://192.168.1.100:554/stream1")
DEVICE_ID: str = os.getenv("DEVICE_ID", "line1-cam01")
CAMERA_ID: str = os.getenv("CAMERA_ID", "cam01")

# Milliseconds between captured frames (500 = 2 fps)  -- timelapse mode only
CAPTURE_INTERVAL_MS: int = int(os.getenv("CAPTURE_INTERVAL_MS", "500"))

# JPEG encode quality [1-100]
JPEG_QUALITY: int = int(os.getenv("JPEG_QUALITY", "85"))

# Seconds to wait before retrying a broken RTSP connection
RECONNECT_DELAY_S: float = float(os.getenv("RECONNECT_DELAY_S", "5.0"))

# Maximum number of consecutive reconnect attempts before exiting
MAX_RECONNECT_ATTEMPTS: int = int(os.getenv("MAX_RECONNECT_ATTEMPTS", "10"))

# ---------------------------------------------------------------------------
# Capture mode
#   timelapse  - capture every CAPTURE_INTERVAL_MS milliseconds (default)
#   kafka      - capture once per message on KAFKA_TRIGGER_TOPIC
# ---------------------------------------------------------------------------
TRIGGER_MODE: str = os.getenv("TRIGGER_MODE", "timelapse").lower()

# ---------------------------------------------------------------------------
# Kafka
# ---------------------------------------------------------------------------
KAFKA_BOOTSTRAP_SERVERS: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_OUTPUT_TOPIC: str = os.getenv("KAFKA_OUTPUT_TOPIC", "camera.images")
# Topic to subscribe for trigger messages (kafka mode only)
KAFKA_TRIGGER_TOPIC: str = os.getenv("KAFKA_TRIGGER_TOPIC", "camera.trigger")
# Consumer group for trigger mode
KAFKA_CONSUMER_GROUP: str = os.getenv("KAFKA_CONSUMER_GROUP", "camera-ingest")
