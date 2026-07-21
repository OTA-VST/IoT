"""
HTTP alert sender with exponential-backoff retry.
"""
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

import requests

from config import (
    ALERT_ENDPOINT_TIMEOUT_S,
    ALERT_ENDPOINT_URL,
    ALERT_MAX_RETRIES,
    ALERT_RETRY_BACKOFF_S,
    NG_RATE_THRESHOLD,
)

logger = logging.getLogger(__name__)


def send_alert(payload: dict[str, Any]) -> bool:
    payload["timestamp"] = datetime.now(timezone.utc).isoformat()
    payload["ng_rate_threshold"] = NG_RATE_THRESHOLD
    body = json.dumps(payload, ensure_ascii=False, default=str)
    headers = {"Content-Type": "application/json"}

    for attempt in range(1, ALERT_MAX_RETRIES + 1):
        try:
            resp = requests.post(
                ALERT_ENDPOINT_URL,
                data=body,
                headers=headers,
                timeout=ALERT_ENDPOINT_TIMEOUT_S,
            )
            resp.raise_for_status()
            logger.info(
                "Alert sent (attempt %d/%d): line=%s ng_rate=%.4f status=%d",
                attempt, ALERT_MAX_RETRIES,
                payload.get("line_id"),
                payload.get("ng_rate", 0),
                resp.status_code,
            )
            return True
        except requests.RequestException as exc:
            logger.warning("Alert POST failed (attempt %d/%d): %s", attempt, ALERT_MAX_RETRIES, exc)
            if attempt < ALERT_MAX_RETRIES:
                time.sleep(ALERT_RETRY_BACKOFF_S * attempt)

    logger.error("All %d alert retries exhausted for line=%s", ALERT_MAX_RETRIES, payload.get("line_id"))
    return False
