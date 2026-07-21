"""
GET /api/stats/lines – per-line NG rate (last 24h, from line_stats view)
"""
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from models import LineStats

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("/lines", response_model=list[LineStats])
async def line_stats(
    session: AsyncSession = Depends(get_session),
) -> list[LineStats]:
    """Return NG rate statistics per line for the last 24 hours."""
    result = await session.execute(text("SELECT * FROM line_stats"))
    rows = result.mappings().all()
    return [LineStats(**dict(row)) for row in rows]
