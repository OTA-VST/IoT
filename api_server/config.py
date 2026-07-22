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
