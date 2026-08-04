"""
API server configuration.
"""
import os

DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://iot:iot@localhost:5432/iot_inspection",
)

API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
API_PORT: int = int(os.getenv("API_PORT", "8080"))

# CORS origins (comma-separated)
CORS_ORIGINS: list[str] = os.getenv("CORS_ORIGINS", "*").split(",")

# API authentication key (empty = disabled, backward compatible)
API_KEY: str = os.getenv("API_KEY", "")

# Pagination default
DEFAULT_PAGE_SIZE: int = int(os.getenv("DEFAULT_PAGE_SIZE", "50"))
MAX_PAGE_SIZE: int = int(os.getenv("MAX_PAGE_SIZE", "500"))

# ---------------------------------------------------------------------------
# Retrain auto-trigger
# ---------------------------------------------------------------------------
# Webhook URL to POST when needs_review count exceeds the threshold.
# Empty string = feature disabled (default).
RETRAIN_WEBHOOK_URL: str = os.getenv("RETRAIN_WEBHOOK_URL", "")

# Number of needs_review=True records that triggers a retrain webhook.
RETRAIN_TRIGGER_THRESHOLD: int = int(os.getenv("RETRAIN_TRIGGER_THRESHOLD", "50"))

# How often (seconds) to poll the DB for the needs_review count.
RETRAIN_CHECK_INTERVAL_S: int = int(os.getenv("RETRAIN_CHECK_INTERVAL_S", "300"))
