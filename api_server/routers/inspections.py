"""
GET /api/inspections – query inspection history
"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import InspectionResult, get_session
from models import InspectionOut, PagedResponse

router = APIRouter(prefix="/api/inspections", tags=["inspections"])


@router.get("", response_model=PagedResponse)
async def list_inspections(
    line_id:      str | None = Query(None),
    device_id:    str | None = Query(None),
    result:       str | None = Query(None, pattern="^(OK|NG)$"),
    needs_review: bool | None = Query(None),
    since:        datetime | None = Query(None),
    until:        datetime | None = Query(None),
    page:         int = Query(1, ge=1),
    size:         int = Query(50, ge=1, le=500),
    session:      AsyncSession = Depends(get_session),
) -> PagedResponse:
    """List inspection results with optional filters."""
    stmt = select(InspectionResult).order_by(
        InspectionResult.timestamp_inferred.desc()
    )
    count_stmt = select(func.count()).select_from(InspectionResult)

    filters = []
    if line_id:
        filters.append(InspectionResult.line_id == line_id)
    if device_id:
        filters.append(InspectionResult.device_id == device_id)
    if result:
        filters.append(InspectionResult.result == result)
    if needs_review is not None:
        filters.append(InspectionResult.needs_review == needs_review)
    if since:
        filters.append(InspectionResult.timestamp_inferred >= since)
    if until:
        filters.append(InspectionResult.timestamp_inferred <= until)

    for f in filters:
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = (await session.execute(count_stmt)).scalar_one()
    rows = (
        await session.execute(stmt.offset((page - 1) * size).limit(size))
    ).scalars().all()

    return PagedResponse(
        total=total,
        page=page,
        size=size,
        items=[InspectionOut.model_validate(r) for r in rows],
    )
