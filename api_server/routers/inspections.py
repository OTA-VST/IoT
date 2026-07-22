"""
POST /api/inspections – receive individual inspection results from ai_inference
GET  /api/inspections – query inspection history
"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import verify_api_key
from database import InspectionResult, get_session
from metrics import (
    inspection_confidence,
    inspection_needs_review_total,
    inspection_ng_total,
    inspection_ok_total,
)
from models import InspectionIn, InspectionOut, PagedResponse
from websocket_manager import manager as ws_manager

router = APIRouter(prefix="/api/inspections", tags=["inspections"])


def _extract_line_id(device_id: str) -> str:
    """Extract line_id from device_id: 'line1-cam01' -> 'line1'."""
    return device_id.split("-")[0]


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


@router.post("", status_code=201, response_model=InspectionOut, dependencies=[Depends(verify_api_key)])
async def create_inspection(
    body: InspectionIn,
    session: AsyncSession = Depends(get_session),
) -> InspectionOut:
    """Receive a single inspection result from ai_inference and persist it."""
    record = InspectionResult(
        device_id          = body.device_id,
        camera_id          = body.camera_id,
        line_id            = _extract_line_id(body.device_id),
        timestamp_captured = _parse_dt(body.timestamp_captured),
        timestamp_inferred = _parse_dt(body.timestamp_inferred) or datetime.utcnow(),
        result             = body.result,
        defect_class       = body.defect_class,
        confidence         = body.confidence,
        needs_review       = body.needs_review,
    )
    session.add(record)
    await session.commit()
    await session.refresh(record)

    # Update Prometheus metrics
    line_id = record.line_id
    if record.result == "OK":
        inspection_ok_total.labels(line_id=line_id).inc()
    else:
        inspection_ng_total.labels(line_id=line_id).inc()
    inspection_confidence.observe(float(record.confidence))

    # Update needs_review gauge from DB (cheap: indexed column)
    needs_review_count = (
        await session.execute(
            select(func.count()).select_from(InspectionResult).where(
                InspectionResult.needs_review == True  # noqa: E712
            )
        )
    ).scalar_one()
    inspection_needs_review_total.set(needs_review_count)

    # Broadcast to all connected WebSocket clients
    await ws_manager.broadcast({
        "type": "inspection",
        "data": {
            "id": record.id,
            "line_id": record.line_id,
            "device_id": record.device_id,
            "result": record.result,
            "defect_class": record.defect_class,
            "confidence": float(record.confidence),
            "needs_review": record.needs_review,
            "timestamp_inferred": record.timestamp_inferred,
        },
    })

    return InspectionOut.model_validate(record)


@router.get("", response_model=PagedResponse[InspectionOut])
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
) -> PagedResponse[InspectionOut]:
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
