"""
POST /api/alerts  – receive NG-rate alerts from spark_aggregator
GET  /api/alerts  – list / filter alerts
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import verify_api_key
from database import InspectionAlert, get_session
from models import AlertIn, AlertOut, PagedResponse

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.post("", status_code=201, response_model=AlertOut, dependencies=[Depends(verify_api_key)])
async def receive_alert(
    body: AlertIn,
    session: AsyncSession = Depends(get_session),
) -> AlertOut:
    """Receive an alert from spark_aggregator and persist it."""
    def _parse_dt(s: str | None) -> datetime | None:
        if not s:
            return None
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None

    alert = InspectionAlert(
        alert_type        = body.alert_type,
        line_id           = body.line_id,
        device_id         = body.device_id,
        window_start      = _parse_dt(body.window_start),
        window_end        = _parse_dt(body.window_end),
        total_count       = body.total_count,
        ng_count          = body.ng_count,
        ng_rate           = body.ng_rate,
        ng_rate_threshold = body.ng_rate_threshold,
        defect_breakdown  = body.defect_breakdown,
    )
    session.add(alert)
    await session.commit()
    await session.refresh(alert)
    return AlertOut.model_validate(alert)


@router.get("", response_model=PagedResponse)
async def list_alerts(
    line_id:  str | None = Query(None),
    since:    datetime | None = Query(None),
    until:    datetime | None = Query(None),
    page:     int = Query(1, ge=1),
    size:     int = Query(50, ge=1, le=500),
    session:  AsyncSession = Depends(get_session),
) -> PagedResponse:
    """List alerts with optional filters."""
    stmt = select(InspectionAlert).order_by(InspectionAlert.created_at.desc())
    count_stmt = select(func.count()).select_from(InspectionAlert)

    if line_id:
        stmt = stmt.where(InspectionAlert.line_id == line_id)
        count_stmt = count_stmt.where(InspectionAlert.line_id == line_id)
    if since:
        stmt = stmt.where(InspectionAlert.created_at >= since)
        count_stmt = count_stmt.where(InspectionAlert.created_at >= since)
    if until:
        stmt = stmt.where(InspectionAlert.created_at <= until)
        count_stmt = count_stmt.where(InspectionAlert.created_at <= until)

    total = (await session.execute(count_stmt)).scalar_one()
    rows = (await session.execute(stmt.offset((page - 1) * size).limit(size))).scalars().all()

    return PagedResponse(
        total=total,
        page=page,
        size=size,
        items=[AlertOut.model_validate(r) for r in rows],
    )
