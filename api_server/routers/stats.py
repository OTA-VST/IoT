"""
GET /api/stats          – overall inspection summary (total, ok, ng, ng_rate, needs_review)
GET /api/stats/lines    – per-line NG rate (last 24h, from line_stats view)
GET /api/stats/cameras  – per-camera NG rate (last 24h, from camera_stats view)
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


@router.get("/cameras")
async def camera_stats(
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    """Return NG rate statistics per camera for the last 24 hours."""
    try:
        result = await session.execute(text("SELECT * FROM camera_stats"))
        rows = result.mappings().all()
        return [dict(row) for row in rows]
    except Exception:
        # camera_stats view may not exist if 003_multi_camera.sql was not applied
        result = await session.execute(
            text("""
                SELECT
                    camera_id,
                    line_id,
                    COUNT(*) AS total_count,
                    SUM(CASE WHEN result = 'NG' THEN 1 ELSE 0 END) AS ng_count,
                    ROUND(
                        SUM(CASE WHEN result = 'NG' THEN 1 ELSE 0 END)::NUMERIC
                        / NULLIF(COUNT(*), 0) * 100, 2
                    ) AS ng_rate_pct,
                    MAX(timestamp_inferred) AS last_inspected_at
                FROM inspection_results
                WHERE timestamp_inferred > NOW() - INTERVAL '24 hours'
                GROUP BY camera_id, line_id
                ORDER BY line_id, camera_id
            """)
        )
        rows = result.mappings().all()
        return [dict(row) for row in rows]

