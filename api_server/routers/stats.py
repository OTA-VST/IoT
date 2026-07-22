"""
GET /api/stats        – overall inspection summary (total, ok, ng, ng_rate, needs_review)
GET /api/stats/lines  – per-line NG rate (last 24h, from line_stats view)
"""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from database import InspectionResult, get_session
from models import LineStats

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("")
async def overall_stats(
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return overall inspection counts and NG rate."""
    total: int = (
        await session.execute(select(func.count()).select_from(InspectionResult))
    ).scalar_one()
    ng: int = (
        await session.execute(
            select(func.count()).select_from(InspectionResult).where(
                InspectionResult.result == "NG"
            )
        )
    ).scalar_one()
    needs_review: int = (
        await session.execute(
            select(func.count()).select_from(InspectionResult).where(
                InspectionResult.needs_review == True  # noqa: E712
            )
        )
    ).scalar_one()
    ok = total - ng
    return {
        "total": total,
        "ok": ok,
        "ng": ng,
        "ng_rate": round(ng / total, 4) if total else 0.0,
        "needs_review": needs_review,
    }


@router.get("/lines", response_model=list[LineStats])
async def line_stats(
    session: AsyncSession = Depends(get_session),
) -> list[LineStats]:
    """Return NG rate statistics per line for the last 24 hours."""
    result = await session.execute(text("SELECT * FROM line_stats"))
    rows = result.mappings().all()
    return [LineStats(**dict(row)) for row in rows]
