"""
Configuration for the Spark aggregation / alerting service.
All values can be overridden via environment variables.
"""

import os

# ---------------------------------------------------------------------------
# Kafka
# ---------------------------------------------------------------------------
KAFKA_BOOTSTRAP_SERVERS: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_INPUT_TOPIC: str = os.getenv("KAFKA_INPUT_TOPIC", "ai.inspection.results")

# ---------------------------------------------------------------------------
# Spark
# ---------------------------------------------------------------------------
SPARK_APP_NAME: str = os.getenv("SPARK_APP_NAME", "IoT-Inspection-Aggregator")
SPARK_MASTER: str = os.getenv("SPARK_MASTER", "local[*]")

# Checkpoint directory (use HDFS / S3 path in production)
SPARK_CHECKPOINT_DIR: str = os.getenv("SPARK_CHECKPOINT_DIR", "/tmp/spark_checkpoint")

# Separate checkpoint for inspection_results write stream
SPARK_CHECKPOINT_DIR_RESULTS: str = os.getenv(
    "SPARK_CHECKPOINT_DIR_RESULTS", "/tmp/spark_checkpoint_results"
)

# Processing watermark tolerance (late-arriving data)
WATERMARK_DELAY: str = os.getenv("WATERMARK_DELAY", "30 seconds")

# Tumbling window size for aggregation
WINDOW_DURATION: str = os.getenv("WINDOW_DURATION", "1 minute")

# Trigger interval ("0 seconds" = micro-batch as fast as possible)
TRIGGER_INTERVAL: str = os.getenv("TRIGGER_INTERVAL", "10 seconds")

# ---------------------------------------------------------------------------
# Alert thresholds
# ---------------------------------------------------------------------------
# NG rate [0.0 - 1.0] above which an alert is fired
NG_RATE_THRESHOLD: float = float(os.getenv("NG_RATE_THRESHOLD", "0.05"))

# Minimum number of inspections in a window before alerting (avoids noise)
MIN_INSPECTION_COUNT: int = int(os.getenv("MIN_INSPECTION_COUNT", "5"))

# ---------------------------------------------------------------------------
# HTTP alert endpoint
# ---------------------------------------------------------------------------
ALERT_ENDPOINT_URL: str = os.getenv(
    "ALERT_ENDPOINT_URL", "http://localhost:8080/api/alerts"
)
ALERT_ENDPOINT_TIMEOUT_S: float = float(os.getenv("ALERT_ENDPOINT_TIMEOUT_S", "5.0"))
ALERT_MAX_RETRIES: int = int(os.getenv("ALERT_MAX_RETRIES", "3"))
ALERT_RETRY_BACKOFF_S: float = float(os.getenv("ALERT_RETRY_BACKOFF_S", "1.0"))
# API authentication key (must match API_KEY on api-server; empty = disabled)
API_KEY: str = os.getenv("API_KEY", "")

# ---------------------------------------------------------------------------
# PostgreSQL (JDBC)
# ---------------------------------------------------------------------------
POSTGRES_URL: str = os.getenv(
    "POSTGRES_URL",
    "jdbc:postgresql://localhost:5432/iot_inspection",
)
POSTGRES_USER: str = os.getenv("POSTGRES_USER", "iot")
POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "iot")
