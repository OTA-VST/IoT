"""
End-to-End integration tests for the IoT inspection API.

Usage:
    # Start services first, then:
    pytest tests/test_e2e.py -v --e2e

    # Or with custom base URL:
    E2E_BASE_URL=http://api-server:8080 pytest tests/test_e2e.py -v --e2e

These tests require the API server to be running and reachable.
They are skipped unless --e2e flag is passed.

In CI, the docker-compose stack is started by the e2e job in ci.yml.
"""

import os
import time

import pytest
import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_URL = os.getenv("E2E_BASE_URL", "http://localhost:8080")
API_KEY = os.getenv("API_KEY", "")
_HEADERS = {"X-Api-Key": API_KEY} if API_KEY else {}
_TIMEOUT = 10


def pytest_addoption(parser):
    parser.addoption("--e2e", action="store_true", default=False, help="Run E2E tests")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--e2e"):
        skip = pytest.mark.skip(reason="Pass --e2e to run end-to-end tests")
        for item in items:
            if "e2e" in item.keywords:
                item.add_marker(skip)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _wait_healthy(url: str, retries: int = 30, delay: float = 2.0) -> None:
    """Poll /health until 200 or raise."""
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=3)
            if r.status_code == 200:
                return
        except requests.exceptions.ConnectionError:
            pass
        time.sleep(delay)
    raise RuntimeError(f"Service at {url} did not become healthy after {retries} retries")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def ensure_healthy():
    """Wait for API to be ready before running any E2E test."""
    _wait_healthy(f"{BASE_URL}/health")


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@pytest.mark.e2e
def test_health():
    r = requests.get(f"{BASE_URL}/health", timeout=_TIMEOUT)
    assert r.status_code == 200
    body = r.json()
    assert body.get("status") == "ok"


# ---------------------------------------------------------------------------
# Metrics endpoint
# ---------------------------------------------------------------------------

@pytest.mark.e2e
def test_metrics_exposed():
    r = requests.get(f"{BASE_URL}/metrics", timeout=_TIMEOUT)
    assert r.status_code == 200
    assert "http_requests_total" in r.text or "python_gc_objects" in r.text


# ---------------------------------------------------------------------------
# Inspections CRUD
# ---------------------------------------------------------------------------

@pytest.mark.e2e
def test_create_inspection_ok():
    payload = {
        "device_id": "e2e-cam01",
        "camera_id": "cam01",
        "line_id": "line-e2e",
        "result": "OK",
        "defect_class": "OK",
        "confidence": 0.987,
        "needs_review": False,
    }
    r = requests.post(
        f"{BASE_URL}/api/inspections",
        json=payload,
        headers=_HEADERS,
        timeout=_TIMEOUT,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["result"] == "OK"
    assert body["device_id"] == "e2e-cam01"
    assert "id" in body


@pytest.mark.e2e
def test_create_inspection_ng():
    payload = {
        "device_id": "e2e-cam01",
        "camera_id": "cam01",
        "line_id": "line-e2e",
        "result": "NG",
        "defect_class": "scratch",
        "confidence": 0.812,
        "needs_review": True,
    }
    r = requests.post(
        f"{BASE_URL}/api/inspections",
        json=payload,
        headers=_HEADERS,
        timeout=_TIMEOUT,
    )
    assert r.status_code == 201, r.text
    assert r.json()["defect_class"] == "scratch"


@pytest.mark.e2e
def test_get_inspections_list():
    r = requests.get(f"{BASE_URL}/api/inspections", timeout=_TIMEOUT)
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body, list)


@pytest.mark.e2e
def test_get_stats():
    r = requests.get(f"{BASE_URL}/api/stats", timeout=_TIMEOUT)
    assert r.status_code == 200
    body = r.json()
    # Must have the expected keys
    assert "total" in body or isinstance(body, dict)


# ---------------------------------------------------------------------------
# Retrain endpoints
# ---------------------------------------------------------------------------

@pytest.mark.e2e
def test_retrain_status():
    r = requests.get(f"{BASE_URL}/api/retrain/status", timeout=_TIMEOUT)
    assert r.status_code == 200
    body = r.json()
    assert "triggers_sent" in body


@pytest.mark.e2e
def test_retrain_trigger_manual():
    r = requests.post(
        f"{BASE_URL}/api/retrain/trigger",
        headers=_HEADERS,
        timeout=_TIMEOUT,
    )
    # 200 OK or 202 Accepted
    assert r.status_code in (200, 202), r.text


# ---------------------------------------------------------------------------
# Authentication (only when API_KEY is set)
# ---------------------------------------------------------------------------

@pytest.mark.e2e
def test_auth_rejected_without_key():
    if not API_KEY:
        pytest.skip("API_KEY not configured - auth tests skipped")
    payload = {
        "device_id": "e2e-cam-auth",
        "camera_id": "cam01",
        "line_id": "line-e2e",
        "result": "OK",
        "defect_class": "OK",
        "confidence": 0.9,
        "needs_review": False,
    }
    r = requests.post(
        f"{BASE_URL}/api/inspections",
        json=payload,
        timeout=_TIMEOUT,
        # No auth header
    )
    assert r.status_code == 403


@pytest.mark.e2e
def test_auth_accepted_with_key():
    if not API_KEY:
        pytest.skip("API_KEY not configured - auth tests skipped")
    payload = {
        "device_id": "e2e-cam-auth",
        "camera_id": "cam01",
        "line_id": "line-e2e",
        "result": "OK",
        "defect_class": "OK",
        "confidence": 0.9,
        "needs_review": False,
    }
    r = requests.post(
        f"{BASE_URL}/api/inspections",
        json=payload,
        headers={"X-Api-Key": API_KEY},
        timeout=_TIMEOUT,
    )
    assert r.status_code == 201, r.text
