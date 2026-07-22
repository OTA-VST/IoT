"""
Configuration for the AI inspection inference service.
All values can be overridden via environment variables.
"""

import os

# ---------------------------------------------------------------------------
# Kafka
# ---------------------------------------------------------------------------
KAFKA_BOOTSTRAP_SERVERS: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_INPUT_TOPIC: str = os.getenv("KAFKA_INPUT_TOPIC", "camera.images")
KAFKA_OUTPUT_TOPIC: str = os.getenv("KAFKA_OUTPUT_TOPIC", "ai.inspection.results")
KAFKA_GROUP_ID: str = os.getenv("KAFKA_GROUP_ID", "ai-inspection-group")
KAFKA_AUTO_OFFSET_RESET: str = os.getenv("KAFKA_AUTO_OFFSET_RESET", "latest")

# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
MODEL_PATH: str = os.getenv(
    "MODEL_PATH", "weights/efficientnet_b0_inspection.pth"
)
MODEL_NUM_CLASSES: int = int(os.getenv("MODEL_NUM_CLASSES", "4"))

# Hot reload: seconds between mtime checks (0 = disabled)
MODEL_RELOAD_POLL_S: float = float(os.getenv("MODEL_RELOAD_POLL_S", "30"))

# Class index → label mapping (index 0 must always be "OK")
CLASS_NAMES: list[str] = os.getenv(
    "CLASS_NAMES", "OK,scratch,dent,stain"
).split(",")

# Inference image size (H, W)
IMAGE_SIZE: tuple[int, int] = (224, 224)

# Results whose confidence is below this threshold are flagged for manual review
CONFIDENCE_THRESHOLD: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.70"))

# ---------------------------------------------------------------------------
# API Server (direct write for real-time inspection_results)
# ---------------------------------------------------------------------------
# Set to empty string to disable direct API writes (Spark JDBC path only)
API_SERVER_URL: str = os.getenv("API_SERVER_URL", "http://api-server:8080")
API_POST_TIMEOUT_S: float = float(os.getenv("API_POST_TIMEOUT_S", "2.0"))
# API authentication key (must match API_KEY on api-server; empty = disabled)
API_KEY: str = os.getenv("API_KEY", "")

# ---------------------------------------------------------------------------
# Dead Letter Queue
# ---------------------------------------------------------------------------
KAFKA_DLQ_TOPIC: str = os.getenv("KAFKA_DLQ_TOPIC", "camera.images.dlq")
