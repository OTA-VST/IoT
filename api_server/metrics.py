"""
Custom Prometheus metrics for the IoT Inspection API.

Automatic HTTP metrics (request count, latency histogram) are provided by
prometheus-fastapi-instrumentator and registered in main.py.

This module defines domain-specific counters/gauges that are updated by
the inspection router each time a result is stored.
"""
from prometheus_client import Counter, Gauge, Histogram

# ---------------------------------------------------------------------------
# Inspection counters (labels: line_id)
# ---------------------------------------------------------------------------
inspection_ok_total = Counter(
    "inspection_ok_total",
    "Total number of OK inspection results",
    ["line_id"],
)

inspection_ng_total = Counter(
    "inspection_ng_total",
    "Total number of NG inspection results",
    ["line_id"],
)

# ---------------------------------------------------------------------------
# Confidence histogram
# ---------------------------------------------------------------------------
inspection_confidence = Histogram(
    "inspection_confidence",
    "Distribution of model confidence scores",
    buckets=[0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 0.99, 1.0],
)

# ---------------------------------------------------------------------------
# Needs-review gauge (updated on each POST so value stays current)
# ---------------------------------------------------------------------------
inspection_needs_review_total = Gauge(
    "inspection_needs_review_total",
    "Current number of inspection results flagged for manual review",
)
