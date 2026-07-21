"""
Unit tests for api_server (FastAPI).
Uses in-memory SQLite via aiosqlite so no real PostgreSQL is needed.
"""
import sys
import types
import pytest

# Provide a stub config before importing api_server modules
import types as _types
_cfg = _types.ModuleType("config")
_cfg.DATABASE_URL = "sqlite+aiosqlite:///:memory:"
_cfg.API_HOST = "0.0.0.0"
_cfg.API_PORT = 8080
_cfg.CORS_ORIGINS = ["*"]
sys.modules.setdefault("config", _cfg)

pytest_plugins = ("anyio",)


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
async def app():
    from httpx import AsyncClient, ASGITransport

    # Patch DATABASE_URL to SQLite before importing app modules
    import config
    config.DATABASE_URL = "sqlite+aiosqlite:///:memory:"

    from database import Base, engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    from main import app as _app
    return _app


@pytest.fixture(scope="session")
async def client(app):
    from httpx import AsyncClient, ASGITransport
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


class TestHealth:
    async def test_health_returns_ok(self, client):
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


class TestAlerts:
    SAMPLE_ALERT = {
        "alert_type": "NG_RATE_EXCEEDED",
        "line_id": "line1",
        "device_id": "line1-cam01",
        "window_start": "2026-07-21T05:00:00Z",
        "window_end": "2026-07-21T05:01:00Z",
        "total_count": 120,
        "ng_count": 10,
        "ng_rate": 0.0833,
        "ng_rate_threshold": 0.05,
        "defect_breakdown": {"scratch": 6, "dent": 3, "stain": 1},
    }

    async def test_post_alert_returns_201(self, client):
        resp = await client.post("/api/alerts", json=self.SAMPLE_ALERT)
        assert resp.status_code == 201
        body = resp.json()
        assert body["line_id"] == "line1"
        assert body["ng_rate"] == pytest.approx(0.0833, abs=1e-4)
        assert "id" in body

    async def test_list_alerts_returns_list(self, client):
        resp = await client.get("/api/alerts")
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "total" in body

    async def test_list_alerts_filter_by_line(self, client):
        resp = await client.get("/api/alerts?line_id=line1")
        assert resp.status_code == 200
        for item in resp.json()["items"]:
            assert item["line_id"] == "line1"

    async def test_list_alerts_unknown_line_returns_empty(self, client):
        resp = await client.get("/api/alerts?line_id=nonexistent")
        assert resp.status_code == 200
        assert resp.json()["total"] == 0


class TestInspections:
    async def test_list_inspections_empty_initially(self, client):
        resp = await client.get("/api/inspections")
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body

    async def test_filter_by_result(self, client):
        resp = await client.get("/api/inspections?result=NG")
        assert resp.status_code == 200

    async def test_invalid_result_filter_rejected(self, client):
        resp = await client.get("/api/inspections?result=INVALID")
        assert resp.status_code == 422
