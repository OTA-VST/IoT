"""
Background retrain monitor.

Polls the DB every RETRAIN_CHECK_INTERVAL_S seconds.
When needs_review count >= RETRAIN_TRIGGER_THRESHOLD, POSTs a webhook
to RETRAIN_WEBHOOK_URL and records the trigger in _state.

Designed to run as an asyncio background task inside the FastAPI lifespan.
"""
import asyncio
import logging
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select

from config import (
    RETRAIN_CHECK_INTERVAL_S,
    RETRAIN_TRIGGER_THRESHOLD,
    RETRAIN_WEBHOOK_URL,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-memory state (single-process; reset on restart)
# ---------------------------------------------------------------------------
_state: dict[str, Any] = {
    "last_triggered_at": None,   # datetime | None
    "last_triggered_count": 0,   # int
    "last_checked_at": None,     # datetime | None
    "last_checked_count": 0,     # int
    "total_triggers": 0,         # int
}


def get_status() -> dict[str, Any]:
    """Return a snapshot of the current monitor state."""
    return {
        "enabled": bool(RETRAIN_WEBHOOK_URL),
        "webhook_url": RETRAIN_WEBHOOK_URL or None,
        "threshold": RETRAIN_TRIGGER_THRESHOLD,
        "check_interval_s": RETRAIN_CHECK_INTERVAL_S,
        "last_checked_at": _state["last_checked_at"].isoformat() if _state["last_checked_at"] else None,
        "last_checked_count": _state["last_checked_count"],
        "last_triggered_at": _state["last_triggered_at"].isoformat() if _state["last_triggered_at"] else None,
        "last_triggered_count": _state["last_triggered_count"],
        "total_triggers": _state["total_triggers"],
    }


def _send_webhook(count: int) -> bool:
    """
    POST a retrain trigger payload to RETRAIN_WEBHOOK_URL.

    Uses stdlib urllib so there are no extra dependencies.
    Returns True on HTTP 2xx, False otherwise.
    """
    payload = (
        '{"trigger":"needs_review_threshold",'
        f'"count":{count},'
        f'"threshold":{RETRAIN_TRIGGER_THRESHOLD},'
        f'"timestamp":"{datetime.now(timezone.utc).isoformat()}"'
        "}"
    ).encode("utf-8")
    req = urllib.request.Request(
        RETRAIN_WEBHOOK_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            ok = 200 <= resp.status < 300
            logger.info(
                "Retrain webhook sent: count=%d threshold=%d status=%d",
                count,
                RETRAIN_TRIGGER_THRESHOLD,
                resp.status,
            )
            return ok
    except urllib.error.HTTPError as exc:
        logger.error("Retrain webhook HTTP error: %s %s", exc.code, exc.reason)
        return False
    except Exception as exc:
        logger.error("Retrain webhook failed: %s", exc)
        return False


async def trigger_now(session_factory) -> dict[str, Any]:
    """
    Manually trigger the retrain webhook (used by POST /api/retrain/trigger).

    Returns the result dict regardless of RETRAIN_WEBHOOK_URL setting.
    """
    from database import InspectionResult  # avoid circular import at module level

    async with session_factory() as session:
        count = (
            await session.execute(
                select(func.count()).select_from(InspectionResult).where(
                    InspectionResult.needs_review == True  # noqa: E712
                )
            )
        ).scalar_one()

    triggered = False
    if RETRAIN_WEBHOOK_URL:
        triggered = _send_webhook(count)
        if triggered:
            now = datetime.now(timezone.utc)
            _state["last_triggered_at"] = now
            _state["last_triggered_count"] = count
            _state["total_triggers"] += 1
    else:
        logger.warning("Manual retrain trigger called but RETRAIN_WEBHOOK_URL is not set")

    return {
        "triggered": triggered,
        "needs_review_count": count,
        "webhook_url": RETRAIN_WEBHOOK_URL or None,
    }


async def run_monitor(session_factory) -> None:
    """
    Asyncio background loop.  Exits cleanly on CancelledError.

    Call as: asyncio.create_task(run_monitor(AsyncSessionLocal))
    """
    from database import InspectionResult  # avoid circular import

    if not RETRAIN_WEBHOOK_URL:
        logger.info(
            "Retrain monitor disabled (RETRAIN_WEBHOOK_URL not set)"
        )
        return

    logger.info(
        "Retrain monitor started: threshold=%d interval=%ds webhook=%s",
        RETRAIN_TRIGGER_THRESHOLD,
        RETRAIN_CHECK_INTERVAL_S,
        RETRAIN_WEBHOOK_URL,
    )

    while True:
        try:
            await asyncio.sleep(RETRAIN_CHECK_INTERVAL_S)

            async with session_factory() as session:
                count = (
                    await session.execute(
                        select(func.count()).select_from(InspectionResult).where(
                            InspectionResult.needs_review == True  # noqa: E712
                        )
                    )
                ).scalar_one()

            now = datetime.now(timezone.utc)
            _state["last_checked_at"] = now
            _state["last_checked_count"] = count

            logger.debug("Retrain check: needs_review=%d threshold=%d", count, RETRAIN_TRIGGER_THRESHOLD)

            if count >= RETRAIN_TRIGGER_THRESHOLD:
                # Avoid re-triggering if count has not grown since last trigger
                if count > _state["last_triggered_count"]:
                    if _send_webhook(count):
                        _state["last_triggered_at"] = now
                        _state["last_triggered_count"] = count
                        _state["total_triggers"] += 1

        except asyncio.CancelledError:
            logger.info("Retrain monitor stopped")
            return
        except Exception as exc:
            logger.error("Retrain monitor error (will retry next cycle): %s", exc)
