"""
POST /api/retrain/trigger  - manually fire the retrain webhook (requires API key)
GET  /api/retrain/status   - return current monitor state (public)
"""
from typing import Any

from fastapi import APIRouter, Depends

from auth import verify_api_key
from database import AsyncSessionLocal
from retrain_monitor import get_status, trigger_now

router = APIRouter(prefix="/api/retrain", tags=["retrain"])


@router.post(
    "/trigger",
    dependencies=[Depends(verify_api_key)],
    summary="Manually trigger the retrain webhook",
)
async def manual_trigger() -> dict[str, Any]:
    """
    Fire the retrain webhook immediately regardless of the needs_review count.

    Requires X-Api-Key header when API_KEY is configured.
    """
    return await trigger_now(AsyncSessionLocal)


@router.get("/status", summary="Retrain monitor status")
async def retrain_status() -> dict[str, Any]:
    """Return current state of the retrain auto-trigger monitor."""
    return get_status()
