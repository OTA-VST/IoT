"""
Unit tests for api_server (FastAPI).
Uses in-memory SQLite via aiosqlite so no real PostgreSQL is needed.
"""
import sys
import types as _types

# ---------------------------------------------------------------------------
# Complete config stub – must be set BEFORE any api_server module is imported
# ---------------------------------------------------------------------------
_cfg = _types.ModuleType("config")
_cfg.DATABASE_URL = "sqlite+aiosqlite:///:memory:"
_cfg.API_HOST = "0.0.0.0"
_cfg.API_PORT = 8080
_cfg.CORS_ORIGINS = ["*"]
_cfg.API_KEY = ""
_cfg.DEFAULT_PAGE_SIZE = 50
_cfg.MAX_PAGE_SIZE = 500
_cfg.RETRAIN_WEBHOOK_URL = ""
_cfg.RETRAIN_TRIGGER_THRESHOLD = 50
_cfg.RETRAIN_CHECK_INTERVAL_S = 300
sys.modules["config"] = _cfg

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def client():
    """
    Create a TestClient that starts the full FastAPI lifespan:
      - DB tables created (SQLite in-memory)
      - Retrain monitor task started (exits immediately: RETRAIN_WEBHOOK_URL="")

    Re-set the config stub here (not just at module level) to survive
    any sys.modules cleanup performed by other test fixtures.
    """
    # Re-enforce the config stub in case another test file removed it
    sys.modules["config"] = _cfg

    # Evict any stale api_server modules cached with a different config
    _stale = [
        "main", "database", "retrain_monitor", "metrics", "auth",
        "routers", "routers.alerts", "routers.inspections",
        "routers.stats", "routers.retrain",
    ]
    for name in _stale:
        sys.modules.pop(name, None)

    from main import app  # noqa: PLC0415
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c

    # Cleanup: remove modules so they don't interfere with later tests
    for name in _stale + ["main"]:
        sys.modules.pop(name, None)


# ---------------------------------------------------------------------------
# Tests: health
# ---------------------------------------------------------------------------

class TestHealth:
    def test_health_returns_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Tests: alerts
# ---------------------------------------------------------------------------

class TestAlerts:
    SAMPLE_ALERT = {
        "alert_type": "NG_RATE_EXCEEDED",
        "line_id":    "line1",
        "device_id":  "line1-cam01",
        "window_start":      "2026-07-21T05:00:00Z",
        "window_end":        "2026-07-21T05:01:00Z",
        "total_count":       120,
        "ng_count":          10,
        "ng_rate":           0.0833,
        "ng_rate_threshold": 0.05,
        "defect_breakdown":  {"scratch": 6, "dent": 3, "stain": 1},
    }

    def test_post_alert_returns_201(self, client):
        resp = client.post("/api/alerts", json=self.SAMPLE_ALERT)
        assert resp.status_code == 201
        body = resp.json()
        assert body["line_id"] == "line1"
        assert body["ng_rate"] == pytest.approx(0.0833, abs=1e-4)
        assert "id" in body

    def test_list_alerts_returns_list(self, client):
        resp = client.get("/api/alerts")
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "total" in body

    def test_list_alerts_filter_by_line(self, client):
        resp = client.get("/api/alerts?line_id=line1")
        assert resp.status_code == 200
        for item in resp.json()["items"]:
            assert item["line_id"] == "line1"

    def test_list_alerts_unknown_line_returns_empty(self, client):
        resp = client.get("/api/alerts?line_id=nonexistent")
        assert resp.status_code == 200
        assert resp.json()["total"] == 0


# ---------------------------------------------------------------------------
# Tests: inspections
# ---------------------------------------------------------------------------

class TestInspections:
    def test_list_inspections_empty_initially(self, client):
        resp = client.get("/api/inspections")
        assert resp.status_code == 200
        assert "items" in resp.json()

    def test_filter_by_result(self, client):
        resp = client.get("/api/inspections?result=NG")
        assert resp.status_code == 200

    def test_invalid_result_filter_rejected(self, client):
        resp = client.get("/api/inspections?result=INVALID")
        assert resp.status_code == 422
