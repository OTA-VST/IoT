"""
Unit tests for spark_aggregator/alert_sender.py
Uses requests-mock to avoid real HTTP calls.
"""
import importlib
import sys
import types
import unittest.mock as mock

import pytest


@pytest.fixture(autouse=True)
def patch_config(monkeypatch):
    """Inject a minimal config module so alert_sender imports cleanly."""
    cfg = types.ModuleType("config")
    cfg.ALERT_ENDPOINT_URL = "http://test-api/api/alerts"
    cfg.ALERT_ENDPOINT_TIMEOUT_S = 1.0
    cfg.ALERT_MAX_RETRIES = 3
    cfg.ALERT_RETRY_BACKOFF_S = 0.0   # no sleep in tests
    cfg.NG_RATE_THRESHOLD = 0.05
    cfg.API_KEY = ""
    sys.modules["config"] = cfg
    yield
    sys.modules.pop("config", None)
    sys.modules.pop("alert_sender", None)


@pytest.fixture()
def sender():
    import importlib
    import alert_sender
    importlib.reload(alert_sender)
    return alert_sender


class TestSendAlert:
    def test_success_on_first_attempt(self, sender, requests_mock):
        requests_mock.post("http://test-api/api/alerts", status_code=201)
        payload = {"alert_type": "NG_RATE_EXCEEDED", "line_id": "line1", "ng_rate": 0.1}
        result = sender.send_alert(payload)
        assert result is True
        assert requests_mock.call_count == 1

    def test_retry_on_failure_then_success(self, sender, requests_mock):
        requests_mock.post(
            "http://test-api/api/alerts",
            [{"status_code": 500}, {"status_code": 500}, {"status_code": 201}],
        )
        payload = {"alert_type": "NG_RATE_EXCEEDED", "line_id": "line1", "ng_rate": 0.1}
        result = sender.send_alert(payload)
        assert result is True
        assert requests_mock.call_count == 3

    def test_all_retries_exhausted_returns_false(self, sender, requests_mock):
        requests_mock.post("http://test-api/api/alerts", status_code=500)
        payload = {"alert_type": "NG_RATE_EXCEEDED", "line_id": "line1", "ng_rate": 0.1}
        result = sender.send_alert(payload)
        assert result is False
        assert requests_mock.call_count == 3   # ALERT_MAX_RETRIES = 3

    def test_payload_gets_timestamp_and_threshold(self, sender, requests_mock):
        requests_mock.post("http://test-api/api/alerts", status_code=201)
        payload = {"line_id": "line1", "ng_rate": 0.1}
        sender.send_alert(payload)
        sent = requests_mock.last_request.json()
        assert "timestamp" in sent
        assert sent["ng_rate_threshold"] == 0.05

    def test_connection_error_exhausts_retries(self, sender, requests_mock):
        import requests
        requests_mock.post(
            "http://test-api/api/alerts",
            exc=requests.exceptions.ConnectionError("refused"),
        )
        result = sender.send_alert({"line_id": "line1", "ng_rate": 0.1})
        assert result is False
