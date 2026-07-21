"""
Pydantic request / response schemas.
"""
from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Alert
# ---------------------------------------------------------------------------

class AlertIn(BaseModel):
    """Payload POSTed by spark_aggregator."""
    alert_type:        str = "NG_RATE_EXCEEDED"
    line_id:           str
    device_id:         str
    window_start:      str
    window_end:        str
    total_count:       int
    ng_count:          int
    ng_rate:           float
    ng_rate_threshold: float
    defect_breakdown:  dict[str, Any] | None = None
    timestamp:         str | None = None


class AlertOut(BaseModel):
    id:                int
    alert_type:        str
    line_id:           str
    device_id:         str
    window_start:      datetime
    window_end:        datetime
    total_count:       int
    ng_count:          int
    ng_rate:           float
    ng_rate_threshold: float
    defect_breakdown:  dict[str, Any] | None
    created_at:        datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Inspection result
# ---------------------------------------------------------------------------

class InspectionIn(BaseModel):
    """Payload POSTed by ai_inference service."""
    device_id:          str
    camera_id:          str
    timestamp_captured: str | None = None
    timestamp_inferred: str
    result:             str = Field(pattern="^(OK|NG)$")
    defect_class:       str
    confidence:         float = Field(ge=0.0, le=1.0)
    needs_review:       bool = False


class InspectionOut(BaseModel):
    id:                 int
    device_id:          str
    camera_id:          str
    line_id:            str
    timestamp_captured: datetime | None
    timestamp_inferred: datetime
    result:             str
    defect_class:       str
    confidence:         float
    needs_review:       bool
    created_at:         datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Line stats
# ---------------------------------------------------------------------------

class LineStats(BaseModel):
    line_id:            str
    total_count:        int
    ng_count:           int
    ng_rate_pct:        float | None
    last_inspected_at:  datetime | None


# ---------------------------------------------------------------------------
# Common wrappers
# ---------------------------------------------------------------------------

class PagedResponse(BaseModel, Generic[T]):
    total: int
    page:  int
    size:  int
    items: list[T]
